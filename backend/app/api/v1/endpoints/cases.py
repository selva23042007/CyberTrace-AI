"""Enterprise Case Management REST API endpoints (RBAC + case-level access enforced)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_case_access, require_permissions
from app.core.exceptions import ConflictError
from app.core.responses import ok, paginated
from app.database.session import get_db
from app.models.case import Case
from app.models.enums import CasePriority, CaseSeverity, CaseStatus
from app.models.user import User
from app.repositories.case_repository import CaseRepository
from app.repositories.user_repository import UserRepository
from app.schemas.case import (
    CaseActivityResponse,
    CaseAssignmentHistoryResponse,
    CaseAssignRequest,
    CaseCreateRequest,
    CaseDetailResponse,
    CaseMemberAddRequest,
    CaseMemberResponse,
    CaseNoteCreateRequest,
    CaseNoteResponse,
    CaseNoteUpdateRequest,
    CaseReasonRequest,
    CaseStatusChangeRequest,
    CaseStatusHistoryResponse,
    CaseSummaryResponse,
    CaseTagAddRequest,
    CaseTagResponse,
    CaseUpdateRequest,
    UserBriefResponse,
)
from app.schemas.common import ApiResponse
from app.security.rbac import Permission
from app.services.case_service import CaseService, compute_available_actions

router = APIRouter(prefix="/cases", tags=["Cases"])


def _brief_user(db: Session, user_id: uuid.UUID | None) -> UserBriefResponse | None:
    if user_id is None:
        return None
    u = UserRepository(db).get_by_id(user_id)
    return UserBriefResponse.model_validate(u) if u else None


def _serialize_detail(db: Session, case: Case, actor: User) -> CaseDetailResponse:
    active_members = CaseRepository(db).list_members(case.id, active_only=True)
    return CaseDetailResponse(
        id=case.id,
        case_reference=case.case_reference,
        title=case.title,
        description=case.description,
        case_type=case.case_type,
        priority=case.priority,
        severity=case.severity,
        status=case.status,
        created_by=case.created_by,
        assigned_to=case.assigned_to,
        version=case.version,
        created_at=case.created_at,
        updated_at=case.updated_at,
        opened_at=case.opened_at,
        closed_at=case.closed_at,
        archived_at=case.archived_at,
        closure_reason=case.closure_reason,
        tags=[CaseTagResponse.model_validate(t) for t in case.tags],
        creator=_brief_user(db, case.created_by),
        assignee=_brief_user(db, case.assigned_to),
        active_members=[
            CaseMemberResponse(
                id=m.id,
                case_id=m.case_id,
                user_id=m.user_id,
                member_role=m.member_role,
                access_level=m.access_level,
                is_active=m.is_active,
                added_by=m.added_by,
                added_at=m.added_at,
                removed_at=m.removed_at,
                user=_brief_user(db, m.user_id),
            )
            for m in active_members
        ],
        available_actions=compute_available_actions(case, actor),
    )


@router.post(
    "", response_model=ApiResponse[CaseDetailResponse], status_code=status.HTTP_201_CREATED
)
@router.post(
    "/",
    response_model=ApiResponse[CaseDetailResponse],
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def create_case(
    payload: CaseCreateRequest,
    request: Request,
    actor: User = Depends(require_permissions(Permission.CASES_CREATE)),
    db: Session = Depends(get_db),
) -> ApiResponse[CaseDetailResponse]:
    case = CaseService(db).create_case(
        title=payload.title,
        description=payload.description,
        case_type=payload.case_type,
        priority=payload.priority,
        severity=payload.severity,
        assigned_to=payload.assigned_to,
        created_by=actor.id,
        ip_address=get_client_ip(request),
    )
    return ok(_serialize_detail(db, case, actor), message="Case created.")


@router.get("", response_model=ApiResponse[dict[str, Any]])
@router.get("/", response_model=ApiResponse[dict[str, Any]], include_in_schema=False)
def list_cases(
    case_status: CaseStatus | None = Query(default=None, alias="status"),
    priority: CasePriority | None = Query(default=None),
    severity: CaseSeverity | None = Query(default=None),
    case_type: str | None = Query(default=None, max_length=80),
    assigned_to: uuid.UUID | None = Query(default=None),
    created_by: uuid.UUID | None = Query(default=None),
    tag: str | None = Query(default=None, max_length=64),
    created_after: datetime | None = Query(default=None),
    created_before: datetime | None = Query(default=None),
    search: str | None = Query(default=None, max_length=200),
    sort_by: Literal[
        "created_at", "updated_at", "priority", "severity", "status", "case_reference", "title"
    ] = Query(default="created_at"),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    actor: User = Depends(require_permissions(Permission.CASES_VIEW)),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    rows, total = CaseService(db).list_cases(
        user=actor,
        status=case_status.value if case_status else None,
        priority=priority.value if priority else None,
        severity=severity.value if severity else None,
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
    return paginated(
        [CaseSummaryResponse.model_validate(c).model_dump(mode="json") for c in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{case_id}", response_model=ApiResponse[CaseDetailResponse])
def get_case(
    case: Case = Depends(require_case_access(required_permission=Permission.CASES_VIEW)),
    actor: User = Depends(require_permissions(Permission.CASES_VIEW)),
    db: Session = Depends(get_db),
) -> ApiResponse[CaseDetailResponse]:
    return ok(_serialize_detail(db, case, actor))


@router.patch("/{case_id}", response_model=ApiResponse[CaseDetailResponse])
def update_case(
    case_id: uuid.UUID,
    payload: CaseUpdateRequest,
    request: Request,
    _: Case = Depends(require_case_access(required_permission=Permission.CASES_UPDATE)),
    actor: User = Depends(require_permissions(Permission.CASES_UPDATE)),
    db: Session = Depends(get_db),
) -> ApiResponse[CaseDetailResponse]:
    updated = CaseService(db).update_case(
        case_id=case_id,
        actor=actor,
        version=payload.version,
        title=payload.title,
        description=payload.description,
        case_type=payload.case_type,
        priority=payload.priority,
        severity=payload.severity,
        ip_address=get_client_ip(request),
    )
    return ok(_serialize_detail(db, updated, actor), message="Case updated.")


@router.delete("/{case_id}", response_model=ApiResponse[dict[str, str]])
def delete_case_disabled(
    _: Case = Depends(require_case_access(required_permission=Permission.CASES_VIEW)),
) -> ApiResponse[dict[str, str]]:
    raise ConflictError(
        "Hard deletion of investigation cases is disabled. "
        "Close the case and archive it via POST /api/cases/{case_id}/archive."
    )


@router.put("/{case_id}/assign", response_model=ApiResponse[CaseDetailResponse])
def assign_investigator(
    case_id: uuid.UUID,
    payload: CaseAssignRequest,
    request: Request,
    _: Case = Depends(require_case_access(required_permission=Permission.CASES_ASSIGN)),
    actor: User = Depends(require_permissions(Permission.CASES_ASSIGN)),
    db: Session = Depends(get_db),
) -> ApiResponse[CaseDetailResponse]:
    updated = CaseService(db).assign_investigator(
        case_id=case_id,
        assignee_id=payload.assignee_id,
        actor=actor,
        reason=payload.reason,
        ip_address=get_client_ip(request),
    )
    return ok(_serialize_detail(db, updated, actor), message="Investigator assigned.")


@router.get(
    "/{case_id}/assignments", response_model=ApiResponse[list[CaseAssignmentHistoryResponse]]
)
@router.get(
    "/{case_id}/assignment-history",
    response_model=ApiResponse[list[CaseAssignmentHistoryResponse]],
)
def get_assignment_history(
    case_id: uuid.UUID,
    _: Case = Depends(require_case_access(required_permission=Permission.CASES_HISTORY_VIEW)),
    db: Session = Depends(get_db),
) -> ApiResponse[list[CaseAssignmentHistoryResponse]]:
    rows = CaseService(db).get_case_assignment_history(case_id)
    return ok([CaseAssignmentHistoryResponse.model_validate(r) for r in rows])


@router.get("/{case_id}/members", response_model=ApiResponse[list[CaseMemberResponse]])
def list_members(
    case_id: uuid.UUID,
    _: Case = Depends(require_case_access(required_permission=Permission.CASES_VIEW)),
    db: Session = Depends(get_db),
) -> ApiResponse[list[CaseMemberResponse]]:
    members = CaseRepository(db).list_members(case_id, active_only=True)
    return ok(
        [
            CaseMemberResponse(
                id=m.id,
                case_id=m.case_id,
                user_id=m.user_id,
                member_role=m.member_role,
                access_level=m.access_level,
                is_active=m.is_active,
                added_by=m.added_by,
                added_at=m.added_at,
                removed_at=m.removed_at,
                user=_brief_user(db, m.user_id),
            )
            for m in members
        ]
    )


@router.post(
    "/{case_id}/members",
    response_model=ApiResponse[CaseMemberResponse],
    status_code=status.HTTP_201_CREATED,
)
def add_member(
    case_id: uuid.UUID,
    payload: CaseMemberAddRequest,
    request: Request,
    _: Case = Depends(require_case_access(required_permission=Permission.CASES_MANAGE_MEMBERS)),
    actor: User = Depends(require_permissions(Permission.CASES_MANAGE_MEMBERS)),
    db: Session = Depends(get_db),
) -> ApiResponse[CaseMemberResponse]:
    member = CaseService(db).add_case_member(
        case_id=case_id,
        user_id=payload.user_id,
        member_role=payload.member_role,
        added_by=actor.id,
        ip_address=get_client_ip(request),
    )
    return ok(
        CaseMemberResponse(
            id=member.id,
            case_id=member.case_id,
            user_id=member.user_id,
            member_role=member.member_role,
            access_level=member.access_level,
            is_active=member.is_active,
            added_by=member.added_by,
            added_at=member.added_at,
            removed_at=member.removed_at,
            user=_brief_user(db, member.user_id),
        ),
        message="Case member added.",
    )


@router.delete("/{case_id}/members/{user_id}", response_model=ApiResponse[dict[str, str]])
def remove_member(
    case_id: uuid.UUID,
    user_id: uuid.UUID,
    request: Request,
    _: Case = Depends(require_case_access(required_permission=Permission.CASES_MANAGE_MEMBERS)),
    actor: User = Depends(require_permissions(Permission.CASES_MANAGE_MEMBERS)),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, str]]:
    CaseService(db).remove_case_member(
        case_id=case_id,
        user_id=user_id,
        actor=actor,
        ip_address=get_client_ip(request),
    )
    return ok({"status": "removed", "user_id": str(user_id)})


@router.post("/{case_id}/status", response_model=ApiResponse[CaseDetailResponse])
def change_status(
    case_id: uuid.UUID,
    payload: CaseStatusChangeRequest,
    request: Request,
    _: Case = Depends(require_case_access(required_permission=Permission.CASES_CHANGE_STATUS)),
    actor: User = Depends(require_permissions(Permission.CASES_CHANGE_STATUS)),
    db: Session = Depends(get_db),
) -> ApiResponse[CaseDetailResponse]:
    updated = CaseService(db).change_case_status(
        case_id=case_id,
        new_status=payload.new_status,
        changed_by=actor.id,
        reason=payload.reason,
        expected_version=payload.version,
        ip_address=get_client_ip(request),
    )
    return ok(_serialize_detail(db, updated, actor), message="Case status updated.")


@router.post("/{case_id}/close", response_model=ApiResponse[CaseDetailResponse])
def close_case(
    case_id: uuid.UUID,
    payload: CaseReasonRequest,
    request: Request,
    _: Case = Depends(require_case_access(required_permission=Permission.CASES_CLOSE)),
    actor: User = Depends(require_permissions(Permission.CASES_CLOSE)),
    db: Session = Depends(get_db),
) -> ApiResponse[CaseDetailResponse]:
    updated = CaseService(db).close_case(
        case_id=case_id,
        actor=actor,
        reason=payload.reason,
        version=payload.version,
        ip_address=get_client_ip(request),
    )
    return ok(_serialize_detail(db, updated, actor), message="Case closed.")


@router.post("/{case_id}/reopen", response_model=ApiResponse[CaseDetailResponse])
def reopen_case(
    case_id: uuid.UUID,
    payload: CaseReasonRequest,
    request: Request,
    _: Case = Depends(require_case_access(required_permission=Permission.CASES_REOPEN)),
    actor: User = Depends(require_permissions(Permission.CASES_REOPEN)),
    db: Session = Depends(get_db),
) -> ApiResponse[CaseDetailResponse]:
    updated = CaseService(db).reopen_case(
        case_id=case_id,
        actor=actor,
        reason=payload.reason,
        version=payload.version,
        ip_address=get_client_ip(request),
    )
    return ok(_serialize_detail(db, updated, actor), message="Case reopened.")


@router.post("/{case_id}/archive", response_model=ApiResponse[CaseDetailResponse])
def archive_case(
    case_id: uuid.UUID,
    request: Request,
    payload: CaseReasonRequest | None = None,
    _: Case = Depends(require_case_access(required_permission=Permission.CASES_ARCHIVE)),
    actor: User = Depends(require_permissions(Permission.CASES_ARCHIVE)),
    db: Session = Depends(get_db),
) -> ApiResponse[CaseDetailResponse]:
    updated = CaseService(db).archive_case(
        case_id=case_id,
        actor=actor,
        reason=payload.reason if payload else "Archived",
        version=payload.version if payload else None,
        ip_address=get_client_ip(request),
    )
    return ok(_serialize_detail(db, updated, actor), message="Case archived.")


@router.get("/{case_id}/notes", response_model=ApiResponse[dict[str, Any]])
def list_notes(
    case_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: Case = Depends(require_case_access(required_permission=Permission.CASES_NOTES_VIEW)),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    rows, total = CaseService(db).list_case_notes(case_id=case_id, page=page, page_size=page_size)
    return paginated(
        [CaseNoteResponse.model_validate(n).model_dump(mode="json") for n in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/{case_id}/notes",
    response_model=ApiResponse[CaseNoteResponse],
    status_code=status.HTTP_201_CREATED,
)
def add_note(
    case_id: uuid.UUID,
    payload: CaseNoteCreateRequest,
    request: Request,
    _: Case = Depends(require_case_access(required_permission=Permission.CASES_NOTES_CREATE)),
    actor: User = Depends(require_permissions(Permission.CASES_NOTES_CREATE)),
    db: Session = Depends(get_db),
) -> ApiResponse[CaseNoteResponse]:
    note = CaseService(db).add_case_note(
        case_id=case_id,
        author=actor,
        content=payload.content,
        note_type=payload.note_type,
        is_internal=payload.is_internal,
        ip_address=get_client_ip(request),
    )
    return ok(CaseNoteResponse.model_validate(note), message="Note added.")


@router.get("/{case_id}/notes/{note_id}", response_model=ApiResponse[CaseNoteResponse])
def get_note(
    case_id: uuid.UUID,
    note_id: uuid.UUID,
    _: Case = Depends(require_case_access(required_permission=Permission.CASES_NOTES_VIEW)),
    db: Session = Depends(get_db),
) -> ApiResponse[CaseNoteResponse]:
    note = CaseService(db).get_case_note(case_id=case_id, note_id=note_id)
    return ok(CaseNoteResponse.model_validate(note))


@router.patch("/{case_id}/notes/{note_id}", response_model=ApiResponse[CaseNoteResponse])
def edit_note(
    case_id: uuid.UUID,
    note_id: uuid.UUID,
    payload: CaseNoteUpdateRequest,
    request: Request,
    _: Case = Depends(require_case_access(required_permission=Permission.CASES_NOTES_UPDATE)),
    actor: User = Depends(require_permissions(Permission.CASES_NOTES_UPDATE)),
    db: Session = Depends(get_db),
) -> ApiResponse[CaseNoteResponse]:
    note = CaseService(db).edit_case_note(
        case_id=case_id,
        note_id=note_id,
        actor=actor,
        content=payload.content,
        note_type=payload.note_type,
        ip_address=get_client_ip(request),
    )
    return ok(CaseNoteResponse.model_validate(note), message="Note updated.")


@router.get("/{case_id}/tags", response_model=ApiResponse[list[CaseTagResponse]])
def list_tags(
    case: Case = Depends(require_case_access(required_permission=Permission.CASES_VIEW)),
) -> ApiResponse[list[CaseTagResponse]]:
    return ok([CaseTagResponse.model_validate(t) for t in case.tags])


@router.post(
    "/{case_id}/tags",
    response_model=ApiResponse[CaseTagResponse],
    status_code=status.HTTP_201_CREATED,
)
def add_tag(
    case_id: uuid.UUID,
    payload: CaseTagAddRequest,
    request: Request,
    _: Case = Depends(require_case_access(required_permission=Permission.CASES_TAGS_MANAGE)),
    actor: User = Depends(require_permissions(Permission.CASES_TAGS_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[CaseTagResponse]:
    tag = CaseService(db).add_case_tag(
        case_id=case_id,
        name=payload.name,
        description=payload.description,
        actor=actor,
        ip_address=get_client_ip(request),
    )
    return ok(CaseTagResponse.model_validate(tag), message="Tag attached.")


@router.delete("/{case_id}/tags/{tag_id}", response_model=ApiResponse[dict[str, str]])
def remove_tag(
    case_id: uuid.UUID,
    tag_id: uuid.UUID,
    request: Request,
    _: Case = Depends(require_case_access(required_permission=Permission.CASES_TAGS_MANAGE)),
    actor: User = Depends(require_permissions(Permission.CASES_TAGS_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, str]]:
    CaseService(db).remove_case_tag(
        case_id=case_id,
        tag_id=tag_id,
        actor=actor,
        ip_address=get_client_ip(request),
    )
    return ok({"status": "removed", "tag_id": str(tag_id)})


@router.get("/{case_id}/activity", response_model=ApiResponse[dict[str, Any]])
def get_activity(
    case_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    _: Case = Depends(require_case_access(required_permission=Permission.CASES_ACTIVITY_VIEW)),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    rows, total = CaseService(db).get_case_activity(
        case_id=case_id, page=page, page_size=page_size
    )
    return paginated(
        [CaseActivityResponse.model_validate(a).model_dump(mode="json") for a in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{case_id}/status-history", response_model=ApiResponse[list[CaseStatusHistoryResponse]]
)
def get_status_history(
    case_id: uuid.UUID,
    _: Case = Depends(require_case_access(required_permission=Permission.CASES_HISTORY_VIEW)),
    db: Session = Depends(get_db),
) -> ApiResponse[list[CaseStatusHistoryResponse]]:
    rows = CaseService(db).get_case_status_history(case_id)
    return ok([CaseStatusHistoryResponse.model_validate(r) for r in rows])
