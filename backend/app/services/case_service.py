"""Enterprise Case Management service layer, lifecycle engine, and concurrency controls."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, AuthorizationError, ConflictError, NotFoundError
from app.models.case import (
    Case,
    CaseActivity,
    CaseAssignmentHistory,
    CaseMember,
    CaseNote,
    CaseNoteRevision,
    CaseStatusHistory,
    CaseTag,
    CaseTagLink,
)
from app.models.enums import (
    MEMBER_ROLE_TO_ACCESS_LEVEL,
    CaseAccessLevel,
    CaseMemberRole,
    CaseNoteType,
    CasePriority,
    CaseSeverity,
    CaseStatus,
)
from app.models.user import User
from app.repositories.case_repository import CaseRepository
from app.repositories.user_repository import UserRepository
from app.security.rbac import Permission, has_all_permissions
from app.services.audit_service import AuditService

# Explicit lifecycle state machine (Section 4).
ALLOWED_STATUS_TRANSITIONS: dict[CaseStatus, frozenset[CaseStatus]] = {
    CaseStatus.DRAFT: frozenset({CaseStatus.OPEN}),
    CaseStatus.OPEN: frozenset({CaseStatus.UNDER_INVESTIGATION, CaseStatus.ON_HOLD}),
    CaseStatus.UNDER_INVESTIGATION: frozenset({CaseStatus.PENDING_REVIEW, CaseStatus.ON_HOLD}),
    CaseStatus.PENDING_REVIEW: frozenset({CaseStatus.UNDER_INVESTIGATION, CaseStatus.CLOSED}),
    CaseStatus.ON_HOLD: frozenset({CaseStatus.OPEN, CaseStatus.UNDER_INVESTIGATION}),
    CaseStatus.CLOSED: frozenset({CaseStatus.UNDER_INVESTIGATION, CaseStatus.ARCHIVED}),
    CaseStatus.ARCHIVED: frozenset(),
    # Legacy Task 02 transitions remain valid for existing callers.
    CaseStatus.AUTHORIZED: frozenset({CaseStatus.ACTIVE, CaseStatus.OPEN, CaseStatus.ON_HOLD}),
    CaseStatus.ACTIVE: frozenset({CaseStatus.UNDER_REVIEW, CaseStatus.PAUSED, CaseStatus.CLOSED}),
    CaseStatus.PAUSED: frozenset({CaseStatus.ACTIVE, CaseStatus.OPEN}),
    CaseStatus.UNDER_REVIEW: frozenset({CaseStatus.ACTIVE, CaseStatus.CLOSED}),
}

REASON_REQUIRED_TRANSITIONS: frozenset[CaseStatus] = frozenset(
    {CaseStatus.CLOSED, CaseStatus.ON_HOLD}
)


def compute_available_actions(case: Case, user: User) -> list[str]:
    """Compute safe UI action hints (backend still enforces every action)."""
    perms = set(user.role_names)
    has_view_all = has_all_permissions(perms, (Permission.CASES_VIEW_ALL,))
    actions: list[str] = []
    current = CaseStatus(case.status)
    if current != CaseStatus.ARCHIVED:
        if has_all_permissions(perms, (Permission.CASES_UPDATE,)):
            actions.append("update")
        if has_all_permissions(perms, (Permission.CASES_NOTES_CREATE,)):
            actions.append("add_note")
        if has_all_permissions(perms, (Permission.CASES_ASSIGN,)) or has_view_all:
            actions.append("assign")
        if has_all_permissions(perms, (Permission.CASES_MANAGE_MEMBERS,)):
            actions.append("manage_members")
        if has_all_permissions(perms, (Permission.CASES_TAGS_MANAGE,)):
            actions.append("manage_tags")
    if CaseStatus.CLOSED in ALLOWED_STATUS_TRANSITIONS.get(current, frozenset()):
        if has_all_permissions(perms, (Permission.CASES_CLOSE,)):
            actions.append("close")
    if current == CaseStatus.CLOSED:
        if has_all_permissions(perms, (Permission.CASES_REOPEN,)):
            actions.append("reopen")
        if has_all_permissions(perms, (Permission.CASES_ARCHIVE,)):
            actions.append("archive")
    return actions


class CaseService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._cases = CaseRepository(db)
        self._users = UserRepository(db)
        self._audit = AuditService(db)

    def _record_activity(
        self,
        *,
        case_id: uuid.UUID,
        actor_id: uuid.UUID | None,
        activity_type: str,
        description: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self._cases.add_activity(
            CaseActivity(
                case_id=case_id,
                actor_id=actor_id,
                activity_type=activity_type,
                description=description,
                metadata_json=metadata or {},
            )
        )

    def _check_optimistic_version(self, case: Case, expected_version: int | None) -> None:
        if expected_version is not None and case.version != expected_version:
            raise ConflictError(
                f"Case version conflict (expected {expected_version}, current {case.version}). "
                "Reload the case and retry."
            )

    def create_case(
        self,
        *,
        title: str,
        case_type: str,
        created_by: uuid.UUID,
        description: str = "",
        priority: CasePriority = CasePriority.MEDIUM,
        severity: CaseSeverity = CaseSeverity.MEDIUM,
        assigned_to: uuid.UUID | None = None,
        case_reference: str | None = None,
        ip_address: str | None = None,
    ) -> Case:
        if assigned_to is not None:
            assignee = self._users.get_by_id(assigned_to)
            if assignee is None or not assignee.is_active:
                raise AppError(
                    "Assigned investigator does not exist or is inactive.",
                    code="INVALID_ASSIGNEE",
                )

        reference = (
            case_reference.strip()
            if case_reference
            else self._cases.next_case_reference(datetime.now(UTC).year)
        )
        case = Case(
            case_reference=reference,
            title=title.strip(),
            description=description.strip(),
            case_type=case_type.strip(),
            priority=priority.value,
            severity=severity.value,
            status=CaseStatus.DRAFT.value,
            created_by=created_by,
            assigned_to=assigned_to,
            version=1,
        )
        try:
            self._cases.add(case)
            self._cases.add_member(
                CaseMember(
                    case_id=case.id,
                    user_id=created_by,
                    member_role=CaseMemberRole.CASE_OWNER.value,
                    access_level=CaseAccessLevel.OWNER.value,
                    added_by=created_by,
                    is_active=True,
                )
            )
            if assigned_to is not None and assigned_to != created_by:
                self._cases.add_member(
                    CaseMember(
                        case_id=case.id,
                        user_id=assigned_to,
                        member_role=CaseMemberRole.LEAD_INVESTIGATOR.value,
                        access_level=CaseAccessLevel.EDITOR.value,
                        added_by=created_by,
                        is_active=True,
                    )
                )
                self._cases.add_assignment_history(
                    CaseAssignmentHistory(
                        case_id=case.id,
                        previous_assignee_id=None,
                        new_assignee_id=assigned_to,
                        assigned_by=created_by,
                        reason="Initial assignment on case creation",
                    )
                )
            self._cases.add_status_history(
                CaseStatusHistory(
                    case_id=case.id,
                    previous_status=None,
                    new_status=CaseStatus.DRAFT.value,
                    changed_by=created_by,
                    reason="Initial case creation",
                )
            )
            self._record_activity(
                case_id=case.id,
                actor_id=created_by,
                activity_type="case_created",
                description=f"Case {case.case_reference} created.",
                metadata={"priority": case.priority, "severity": case.severity},
            )
            self._audit.record(
                action="cases.create",
                actor_user_id=created_by,
                case_id=case.id,
                resource_type="case",
                resource_id=str(case.id),
                ip_address=ip_address,
                description=f"Created case {case.case_reference}.",
            )
            self._db.commit()
        except IntegrityError as exc:
            self._db.rollback()
            raise ConflictError(
                "Case reference already exists or references invalid user."
            ) from exc
        self._db.refresh(case)
        return case

    def get_case_by_id(self, case_id: uuid.UUID) -> Case:
        case = self._cases.get_by_id(case_id)
        if case is None:
            raise NotFoundError("Case not found.")
        return case

    def list_cases(
        self,
        *,
        user: User,
        status: str | None = None,
        priority: str | None = None,
        severity: str | None = None,
        case_type: str | None = None,
        assigned_to: uuid.UUID | None = None,
        created_by: uuid.UUID | None = None,
        tag: str | None = None,
        created_after: datetime | None = None,
        created_before: datetime | None = None,
        search: str | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Case], int]:
        if created_after and created_before and created_after > created_before:
            raise AppError("created_after must be earlier than created_before.", code="BAD_FILTER")
        view_all = has_all_permissions(user.role_names, (Permission.CASES_VIEW_ALL,))
        return self._cases.list_accessible_for_user(
            user_id=user.id,
            view_all=view_all,
            status=status,
            priority=priority,
            severity=severity,
            case_type=case_type,
            assigned_to=assigned_to,
            created_by=created_by,
            tag=tag,
            created_after=created_after,
            created_before=created_before,
            search=search,
            sort_by=sort_by,
            sort_order=sort_order,
            page=page,
            page_size=page_size,
        )

    def update_case(
        self,
        *,
        case_id: uuid.UUID,
        actor: User,
        version: int,
        title: str | None = None,
        description: str | None = None,
        case_type: str | None = None,
        priority: CasePriority | None = None,
        severity: CaseSeverity | None = None,
        ip_address: str | None = None,
    ) -> Case:
        case = self.get_case_by_id(case_id)
        if case.status == CaseStatus.ARCHIVED.value:
            raise ConflictError("Archived cases cannot be modified.")
        self._check_optimistic_version(case, version)

        changed: dict[str, Any] = {}
        if title is not None:
            case.title = title.strip()
            changed["title"] = True
        if description is not None:
            case.description = description.strip()
            changed["description"] = True
        if case_type is not None:
            case.case_type = case_type.strip()
            changed["case_type"] = case.case_type
        if priority is not None:
            case.priority = priority.value
            changed["priority"] = case.priority
        if severity is not None:
            case.severity = severity.value
            changed["severity"] = case.severity

        case.version += 1
        self._record_activity(
            case_id=case.id,
            actor_id=actor.id,
            activity_type="case_updated",
            description="Case metadata updated.",
            metadata={"fields": sorted(changed.keys()), "version": case.version},
        )
        self._audit.record(
            action="cases.update",
            actor_user_id=actor.id,
            actor_email=actor.email,
            case_id=case.id,
            resource_type="case",
            resource_id=str(case.id),
            ip_address=ip_address,
            metadata={"fields": sorted(changed.keys()), "version": case.version},
        )
        self._db.commit()
        self._db.refresh(case)
        return case

    def assign_investigator(
        self,
        *,
        case_id: uuid.UUID,
        assignee_id: uuid.UUID,
        actor: User,
        reason: str = "",
        ip_address: str | None = None,
    ) -> Case:
        case = self.get_case_by_id(case_id)
        if case.status == CaseStatus.ARCHIVED.value:
            raise ConflictError("Cannot reassign an archived case.")

        assignee = self._users.get_by_id(assignee_id)
        if assignee is None or not assignee.is_active:
            raise AppError(
                "Target investigator does not exist or is inactive.",
                code="INVALID_ASSIGNEE",
            )

        previous_assignee = case.assigned_to
        case.assigned_to = assignee.id
        case.version += 1

        # Ensure assigned investigator has an active membership row.
        existing = self._cases.get_member(case.id, assignee.id, active_only=True)
        if existing is None:
            self._cases.add_member(
                CaseMember(
                    case_id=case.id,
                    user_id=assignee.id,
                    member_role=CaseMemberRole.LEAD_INVESTIGATOR.value,
                    access_level=CaseAccessLevel.EDITOR.value,
                    added_by=actor.id,
                    is_active=True,
                )
            )

        self._cases.add_assignment_history(
            CaseAssignmentHistory(
                case_id=case.id,
                previous_assignee_id=previous_assignee,
                new_assignee_id=assignee.id,
                assigned_by=actor.id,
                reason=reason.strip(),
            )
        )
        self._record_activity(
            case_id=case.id,
            actor_id=actor.id,
            activity_type="investigator_assigned",
            description="Primary investigator updated.",
            metadata={"new_assignee_id": str(assignee.id)},
        )
        self._audit.record(
            action="cases.assign",
            actor_user_id=actor.id,
            actor_email=actor.email,
            case_id=case.id,
            resource_type="case",
            resource_id=str(case.id),
            ip_address=ip_address,
            metadata={
                "previous_assignee_id": str(previous_assignee) if previous_assignee else None,
                "new_assignee_id": str(assignee.id),
            },
        )
        self._db.commit()
        self._db.refresh(case)
        return case

    def add_case_member(
        self,
        *,
        case_id: uuid.UUID,
        user_id: uuid.UUID,
        member_role: CaseMemberRole,
        added_by: uuid.UUID,
        ip_address: str | None = None,
    ) -> CaseMember:
        case = self.get_case_by_id(case_id)
        target_user = self._users.get_by_id(user_id)
        if target_user is None or not target_user.is_active:
            raise AppError("Target user does not exist or is inactive.", code="INVALID_MEMBER")

        access_level = MEMBER_ROLE_TO_ACCESS_LEVEL[member_role]
        member = CaseMember(
            case_id=case.id,
            user_id=user_id,
            member_role=member_role.value,
            access_level=access_level.value,
            added_by=added_by,
            is_active=True,
        )
        try:
            self._cases.add_member(member)
            self._record_activity(
                case_id=case.id,
                actor_id=added_by,
                activity_type="member_added",
                description="Case member added.",
                metadata={"user_id": str(user_id), "member_role": member_role.value},
            )
            self._audit.record(
                action="cases.member_add",
                actor_user_id=added_by,
                case_id=case.id,
                resource_type="case_member",
                resource_id=str(member.id),
                ip_address=ip_address,
                metadata={"member_user_id": str(user_id), "member_role": member_role.value},
            )
            self._db.commit()
        except IntegrityError as exc:
            self._db.rollback()
            raise ConflictError("User is already an active member of this case.") from exc
        self._db.refresh(member)
        return member

    def add_member(
        self,
        *,
        case_id: uuid.UUID,
        user_id: uuid.UUID,
        access_level: CaseAccessLevel,
        added_by: uuid.UUID,
    ) -> CaseMember:
        """Backward-compatible wrapper for Task 02 callers."""
        reverse_map = {
            CaseAccessLevel.OWNER: CaseMemberRole.CASE_OWNER,
            CaseAccessLevel.EDITOR: CaseMemberRole.INVESTIGATOR,
            CaseAccessLevel.REVIEWER: CaseMemberRole.REVIEWER,
            CaseAccessLevel.READ_ONLY: CaseMemberRole.OBSERVER,
        }
        return self.add_case_member(
            case_id=case_id,
            user_id=user_id,
            member_role=reverse_map[access_level],
            added_by=added_by,
        )

    def remove_case_member(
        self,
        *,
        case_id: uuid.UUID,
        user_id: uuid.UUID,
        actor: User,
        ip_address: str | None = None,
    ) -> None:
        self.get_case_by_id(case_id)
        member = self._cases.get_member(case_id, user_id, active_only=True)
        if member is None:
            raise NotFoundError("Active case membership not found.")
        member.is_active = False
        member.removed_at = datetime.now(UTC)

        self._record_activity(
            case_id=case_id,
            actor_id=actor.id,
            activity_type="member_removed",
            description="Case member removed.",
            metadata={"user_id": str(user_id)},
        )
        self._audit.record(
            action="cases.member_remove",
            actor_user_id=actor.id,
            actor_email=actor.email,
            case_id=case_id,
            resource_type="case_member",
            resource_id=str(member.id),
            ip_address=ip_address,
            metadata={"member_user_id": str(user_id)},
        )
        self._db.commit()

    def change_case_status(
        self,
        *,
        case_id: uuid.UUID,
        new_status: CaseStatus,
        changed_by: uuid.UUID,
        reason: str = "",
        expected_version: int | None = None,
        enforce_transition: bool = True,
        ip_address: str | None = None,
    ) -> Case:
        case = self.get_case_by_id(case_id)
        self._check_optimistic_version(case, expected_version)
        current = CaseStatus(case.status)

        if enforce_transition:
            allowed = ALLOWED_STATUS_TRANSITIONS.get(current, frozenset())
            if new_status not in allowed:
                raise ConflictError(
                    f"Invalid status transition from '{current.value}' to '{new_status.value}'."
                )

        cleaned_reason = reason.strip()
        is_reopen = current == CaseStatus.CLOSED and new_status == CaseStatus.UNDER_INVESTIGATION
        if (new_status in REASON_REQUIRED_TRANSITIONS or is_reopen) and not cleaned_reason:
            raise AppError(
                f"A reason is required when transitioning to '{new_status.value}'.",
                code="REASON_REQUIRED",
            )

        now = datetime.now(UTC)
        previous = case.status
        case.status = new_status.value
        case.version += 1

        if new_status == CaseStatus.OPEN and case.opened_at is None:
            case.opened_at = now
        elif new_status == CaseStatus.CLOSED:
            case.closed_at = now
            case.closure_reason = cleaned_reason
        elif new_status == CaseStatus.ARCHIVED:
            case.archived_at = now
        elif is_reopen:
            case.closed_at = None
            case.closure_reason = None

        activity_type = (
            "case_closed"
            if new_status == CaseStatus.CLOSED
            else "case_reopened"
            if is_reopen
            else "case_archived"
            if new_status == CaseStatus.ARCHIVED
            else "status_changed"
        )
        audit_action = (
            "cases.close"
            if new_status == CaseStatus.CLOSED
            else "cases.reopen"
            if is_reopen
            else "cases.archive"
            if new_status == CaseStatus.ARCHIVED
            else "cases.status_change"
        )
        self._cases.add_status_history(
            CaseStatusHistory(
                case_id=case.id,
                previous_status=previous,
                new_status=new_status.value,
                changed_by=changed_by,
                reason=cleaned_reason,
            )
        )
        self._record_activity(
            case_id=case.id,
            actor_id=changed_by,
            activity_type=activity_type,
            description=f"Status changed from {previous} to {new_status.value}.",
            metadata={"previous_status": previous, "new_status": new_status.value},
        )
        self._audit.record(
            action=audit_action,
            actor_user_id=changed_by,
            case_id=case.id,
            resource_type="case",
            resource_id=str(case.id),
            ip_address=ip_address,
            metadata={"previous_status": previous, "new_status": new_status.value},
        )
        self._db.commit()
        self._db.refresh(case)
        return case

    def transition_status(
        self,
        *,
        case_id: uuid.UUID,
        new_status: CaseStatus,
        changed_by: uuid.UUID,
        reason: str = "",
    ) -> Case:
        """Backward-compatible wrapper for Task 02 callers."""
        return self.change_case_status(
            case_id=case_id,
            new_status=new_status,
            changed_by=changed_by,
            reason=reason,
            enforce_transition=False,
        )

    def close_case(
        self,
        *,
        case_id: uuid.UUID,
        actor: User,
        reason: str,
        version: int | None = None,
        ip_address: str | None = None,
    ) -> Case:
        return self.change_case_status(
            case_id=case_id,
            new_status=CaseStatus.CLOSED,
            changed_by=actor.id,
            reason=reason,
            expected_version=version,
            ip_address=ip_address,
        )

    def reopen_case(
        self,
        *,
        case_id: uuid.UUID,
        actor: User,
        reason: str,
        version: int | None = None,
        ip_address: str | None = None,
    ) -> Case:
        case = self.get_case_by_id(case_id)
        if case.status != CaseStatus.CLOSED.value:
            raise ConflictError("Only closed cases can be reopened.")
        return self.change_case_status(
            case_id=case_id,
            new_status=CaseStatus.UNDER_INVESTIGATION,
            changed_by=actor.id,
            reason=reason,
            expected_version=version,
            ip_address=ip_address,
        )

    def archive_case(
        self,
        *,
        case_id: uuid.UUID,
        actor: User,
        reason: str = "",
        version: int | None = None,
        ip_address: str | None = None,
    ) -> Case:
        case = self.get_case_by_id(case_id)
        if case.status != CaseStatus.CLOSED.value:
            raise ConflictError("Only closed cases can be archived.")
        return self.change_case_status(
            case_id=case_id,
            new_status=CaseStatus.ARCHIVED,
            changed_by=actor.id,
            reason=reason,
            expected_version=version,
            ip_address=ip_address,
        )

    def add_case_note(
        self,
        *,
        case_id: uuid.UUID,
        author: User,
        content: str,
        note_type: CaseNoteType = CaseNoteType.GENERAL,
        is_internal: bool = True,
        ip_address: str | None = None,
    ) -> CaseNote:
        self.get_case_by_id(case_id)
        note = CaseNote(
            case_id=case_id,
            author_id=author.id,
            note_type=note_type.value,
            note=content.strip(),
            is_internal=is_internal,
        )
        self._cases.add_note(note)
        self._record_activity(
            case_id=case_id,
            actor_id=author.id,
            activity_type="note_added",
            description="Investigation note added.",
            metadata={"note_id": str(note.id), "note_type": note_type.value},
        )
        self._audit.record(
            action="cases.note_create",
            actor_user_id=author.id,
            actor_email=author.email,
            case_id=case_id,
            resource_type="case_note",
            resource_id=str(note.id),
            ip_address=ip_address,
            metadata={"note_type": note_type.value},
        )
        self._db.commit()
        self._db.refresh(note)
        return note

    def get_case_note(self, *, case_id: uuid.UUID, note_id: uuid.UUID) -> CaseNote:
        note = self._cases.get_note(note_id)
        if note is None or note.case_id != case_id or note.is_deleted:
            raise NotFoundError("Case note not found.")
        return note

    def edit_case_note(
        self,
        *,
        case_id: uuid.UUID,
        note_id: uuid.UUID,
        actor: User,
        content: str,
        note_type: CaseNoteType | None = None,
        ip_address: str | None = None,
    ) -> CaseNote:
        note = self.get_case_note(case_id=case_id, note_id=note_id)
        is_admin = "admin" in actor.role_names
        if note.author_id != actor.id and not is_admin:
            raise AuthorizationError("Only the note author or an administrator may edit a note.")

        # Preserve immutable revision snapshot before updating content.
        self._cases.add_note_revision(
            CaseNoteRevision(
                note_id=note.id,
                previous_content=note.note,
                edited_by=actor.id,
            )
        )
        note.note = content.strip()
        note.edited_by = actor.id
        if note_type is not None:
            note.note_type = note_type.value

        self._record_activity(
            case_id=case_id,
            actor_id=actor.id,
            activity_type="note_edited",
            description="Investigation note edited (revision preserved).",
            metadata={"note_id": str(note.id)},
        )
        self._audit.record(
            action="cases.note_update",
            actor_user_id=actor.id,
            actor_email=actor.email,
            case_id=case_id,
            resource_type="case_note",
            resource_id=str(note.id),
            ip_address=ip_address,
        )
        self._db.commit()
        self._db.refresh(note)
        return note

    def list_case_notes(
        self, *, case_id: uuid.UUID, page: int = 1, page_size: int = 20
    ) -> tuple[list[CaseNote], int]:
        return self._cases.list_notes(case_id=case_id, page=page, page_size=page_size)

    def add_case_tag(
        self,
        *,
        case_id: uuid.UUID,
        name: str,
        actor: User,
        description: str = "",
        ip_address: str | None = None,
    ) -> CaseTag:
        self.get_case_by_id(case_id)
        normalized = name.strip().lower()
        tag = self._cases.get_tag_by_name(normalized)
        if tag is None:
            tag = CaseTag(name=normalized, description=description.strip(), created_by=actor.id)
            self._cases.add_tag(tag)

        if self._cases.get_tag_link(case_id, tag.id) is not None:
            raise ConflictError(f"Tag '{normalized}' is already attached to this case.")

        self._cases.add_tag_link(CaseTagLink(case_id=case_id, tag_id=tag.id, added_by=actor.id))
        self._record_activity(
            case_id=case_id,
            actor_id=actor.id,
            activity_type="tag_added",
            description=f"Tag '{normalized}' added.",
            metadata={"tag": normalized},
        )
        self._audit.record(
            action="cases.tag_add",
            actor_user_id=actor.id,
            actor_email=actor.email,
            case_id=case_id,
            resource_type="case_tag",
            resource_id=str(tag.id),
            ip_address=ip_address,
            metadata={"tag": normalized},
        )
        self._db.commit()
        self._db.refresh(tag)
        return tag

    def remove_case_tag(
        self,
        *,
        case_id: uuid.UUID,
        tag_id: uuid.UUID,
        actor: User,
        ip_address: str | None = None,
    ) -> None:
        link = self._cases.get_tag_link(case_id, tag_id)
        if link is None:
            raise NotFoundError("Tag is not attached to this case.")
        self._cases.delete_tag_link(link)
        self._record_activity(
            case_id=case_id,
            actor_id=actor.id,
            activity_type="tag_removed",
            description="Tag removed from case.",
            metadata={"tag_id": str(tag_id)},
        )
        self._audit.record(
            action="cases.tag_remove",
            actor_user_id=actor.id,
            actor_email=actor.email,
            case_id=case_id,
            resource_type="case_tag",
            resource_id=str(tag_id),
            ip_address=ip_address,
        )
        self._db.commit()

    def get_case_activity(
        self, *, case_id: uuid.UUID, page: int = 1, page_size: int = 30
    ) -> tuple[list[CaseActivity], int]:
        return self._cases.list_activity(case_id=case_id, page=page, page_size=page_size)

    def get_case_status_history(self, case_id: uuid.UUID) -> list[CaseStatusHistory]:
        return self._cases.list_status_history(case_id)

    def get_case_assignment_history(self, case_id: uuid.UUID) -> list[CaseAssignmentHistory]:
        return self._cases.list_assignment_history(case_id)
