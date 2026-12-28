"""Repositories for cases, atomic reference counters, members, notes, tags, and history."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import asc, desc, func, or_, select, text
from sqlalchemy.orm import Session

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

SAFE_CASE_SORT_COLUMNS = {
    "created_at": Case.created_at,
    "updated_at": Case.updated_at,
    "priority": Case.priority,
    "severity": Case.severity,
    "status": Case.status,
    "case_reference": Case.case_reference,
    "title": Case.title,
}


class CaseRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def next_case_reference(self, year: int) -> str:
        """Atomically allocate the next CYB-YYYY-XXXXXX reference via DB upsert."""
        dialect = self._db.get_bind().dialect.name
        if dialect == "postgresql":
            stmt = text(
                """
                INSERT INTO case_reference_counters (year, last_sequence, updated_at)
                VALUES (:year, 1, CURRENT_TIMESTAMP)
                ON CONFLICT (year) DO UPDATE
                SET last_sequence = case_reference_counters.last_sequence + 1,
                    updated_at = CURRENT_TIMESTAMP
                RETURNING last_sequence
                """
            )
            seq = int(self._db.execute(stmt, {"year": year}).scalar_one())
        else:
            # SQLite 3.35+ supports ON CONFLICT ... DO UPDATE ... RETURNING.
            stmt = text(
                """
                INSERT INTO case_reference_counters (year, last_sequence, updated_at)
                VALUES (:year, 1, CURRENT_TIMESTAMP)
                ON CONFLICT (year) DO UPDATE
                SET last_sequence = last_sequence + 1,
                    updated_at = CURRENT_TIMESTAMP
                RETURNING last_sequence
                """
            )
            seq = int(self._db.execute(stmt, {"year": year}).scalar_one())
        return f"CYB-{year}-{seq:06d}"

    def get_by_id(self, case_id: uuid.UUID) -> Case | None:
        return self._db.get(Case, case_id)

    def get_by_reference(self, case_reference: str) -> Case | None:
        return self._db.scalar(select(Case).where(Case.case_reference == case_reference.strip()))

    def add(self, case: Case) -> Case:
        self._db.add(case)
        self._db.flush()
        return case

    def add_member(self, member: CaseMember) -> CaseMember:
        self._db.add(member)
        self._db.flush()
        return member

    def get_member(
        self,
        case_id: uuid.UUID,
        user_id: uuid.UUID,
        *,
        active_only: bool = False,
    ) -> CaseMember | None:
        stmt = select(CaseMember).where(
            CaseMember.case_id == case_id,
            CaseMember.user_id == user_id,
        )
        if active_only:
            stmt = stmt.where(CaseMember.is_active.is_(True))
        stmt = stmt.order_by(CaseMember.is_active.desc(), CaseMember.added_at.desc())
        return self._db.scalar(stmt)

    def list_members(self, case_id: uuid.UUID, *, active_only: bool = True) -> list[CaseMember]:
        stmt = select(CaseMember).where(CaseMember.case_id == case_id)
        if active_only:
            stmt = stmt.where(CaseMember.is_active.is_(True))
        stmt = stmt.order_by(CaseMember.added_at.asc())
        return list(self._db.scalars(stmt).all())

    def add_note(self, note: CaseNote) -> CaseNote:
        self._db.add(note)
        self._db.flush()
        return note

    def get_note(self, note_id: uuid.UUID) -> CaseNote | None:
        return self._db.get(CaseNote, note_id)

    def add_note_revision(self, revision: CaseNoteRevision) -> CaseNoteRevision:
        self._db.add(revision)
        self._db.flush()
        return revision

    def list_notes(
        self,
        *,
        case_id: uuid.UUID,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[CaseNote], int]:
        cond = (CaseNote.case_id == case_id) & (CaseNote.is_deleted.is_(False))
        total = self._db.scalar(select(func.count()).select_from(CaseNote).where(cond)) or 0
        rows = list(
            self._db.scalars(
                select(CaseNote)
                .where(cond)
                .order_by(CaseNote.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        return rows, int(total)

    def add_status_history(self, entry: CaseStatusHistory) -> CaseStatusHistory:
        self._db.add(entry)
        self._db.flush()
        return entry

    def list_status_history(self, case_id: uuid.UUID) -> list[CaseStatusHistory]:
        return list(
            self._db.scalars(
                select(CaseStatusHistory)
                .where(CaseStatusHistory.case_id == case_id)
                .order_by(CaseStatusHistory.created_at.desc())
            ).all()
        )

    def add_assignment_history(self, entry: CaseAssignmentHistory) -> CaseAssignmentHistory:
        self._db.add(entry)
        self._db.flush()
        return entry

    def list_assignment_history(self, case_id: uuid.UUID) -> list[CaseAssignmentHistory]:
        return list(
            self._db.scalars(
                select(CaseAssignmentHistory)
                .where(CaseAssignmentHistory.case_id == case_id)
                .order_by(CaseAssignmentHistory.assigned_at.desc())
            ).all()
        )

    def get_tag_by_name(self, name: str) -> CaseTag | None:
        return self._db.scalar(select(CaseTag).where(CaseTag.name == name.strip().lower()))

    def get_tag_by_id(self, tag_id: uuid.UUID) -> CaseTag | None:
        return self._db.get(CaseTag, tag_id)

    def add_tag(self, tag: CaseTag) -> CaseTag:
        self._db.add(tag)
        self._db.flush()
        return tag

    def get_tag_link(self, case_id: uuid.UUID, tag_id: uuid.UUID) -> CaseTagLink | None:
        return self._db.scalar(
            select(CaseTagLink).where(
                CaseTagLink.case_id == case_id,
                CaseTagLink.tag_id == tag_id,
            )
        )

    def add_tag_link(self, link: CaseTagLink) -> CaseTagLink:
        self._db.add(link)
        self._db.flush()
        return link

    def delete_tag_link(self, link: CaseTagLink) -> None:
        self._db.delete(link)
        self._db.flush()

    def add_activity(self, activity: CaseActivity) -> CaseActivity:
        self._db.add(activity)
        self._db.flush()
        return activity

    def list_activity(
        self,
        *,
        case_id: uuid.UUID,
        page: int = 1,
        page_size: int = 30,
    ) -> tuple[list[CaseActivity], int]:
        cond = CaseActivity.case_id == case_id
        total = self._db.scalar(select(func.count()).select_from(CaseActivity).where(cond)) or 0
        rows = list(
            self._db.scalars(
                select(CaseActivity)
                .where(cond)
                .order_by(CaseActivity.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        return rows, int(total)

    def list_accessible_for_user(
        self,
        *,
        user_id: uuid.UUID,
        view_all: bool = False,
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
        filters = []
        if not view_all:
            active_member_case_ids = select(CaseMember.case_id).where(
                CaseMember.user_id == user_id,
                CaseMember.is_active.is_(True),
            )
            filters.append(
                or_(
                    Case.created_by == user_id,
                    Case.assigned_to == user_id,
                    Case.id.in_(active_member_case_ids),
                )
            )
        if status:
            filters.append(Case.status == status)
        if priority:
            filters.append(Case.priority == priority)
        if severity:
            filters.append(Case.severity == severity)
        if case_type:
            filters.append(Case.case_type == case_type.strip())
        if assigned_to:
            filters.append(Case.assigned_to == assigned_to)
        if created_by:
            filters.append(Case.created_by == created_by)
        if tag:
            tag_case_ids = (
                select(CaseTagLink.case_id)
                .join(CaseTag, CaseTag.id == CaseTagLink.tag_id)
                .where(CaseTag.name == tag.strip().lower())
            )
            filters.append(Case.id.in_(tag_case_ids))
        if created_after:
            filters.append(Case.created_at >= created_after)
        if created_before:
            filters.append(Case.created_at <= created_before)
        if search:
            pattern = f"%{search.strip()}%"
            filters.append(
                or_(
                    Case.case_reference.ilike(pattern),
                    Case.title.ilike(pattern),
                    Case.description.ilike(pattern),
                )
            )

        count_stmt = select(func.count()).select_from(Case)
        data_stmt = select(Case)
        if filters:
            count_stmt = count_stmt.where(*filters)
            data_stmt = data_stmt.where(*filters)

        total = self._db.scalar(count_stmt) or 0
        sort_col = SAFE_CASE_SORT_COLUMNS.get(sort_by, Case.created_at)
        order_expr = asc(sort_col) if sort_order.lower() == "asc" else desc(sort_col)

        rows = list(
            self._db.scalars(
                data_stmt.order_by(order_expr)
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        return rows, int(total)
