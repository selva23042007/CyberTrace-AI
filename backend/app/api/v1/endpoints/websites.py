"""REST API endpoints for controlled website sessions, adapters, evidence & extractions."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import (
    authorize_nested_case_resource,
    get_client_ip,
    get_current_user,
    require_permissions,
)
from app.core.responses import ok, paginated
from app.database.session import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.evidence import EvidenceResponse
from app.security.rbac import Permission
from app.services.website_service import WebsiteIntelligenceService
from app.websites.playwright_service import PlaywrightBrowserService
from app.websites.registry import get_website_adapter_registry

router = APIRouter(tags=["Website Intelligence"])


class WebsiteSessionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    adapter_id: str = Field(..., min_length=1, max_length=64)
    target_url: str = Field(..., min_length=1, max_length=1024)
    purpose: str = Field(default="", max_length=500)


class WebsiteSessionReasonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(default="", max_length=500)


def _serialize_session(s: Any) -> dict[str, Any]:
    return {
        "id": str(s.id),
        "case_id": str(s.case_id),
        "adapter_id": s.adapter_id,
        "approved_domain": s.approved_domain,
        "target_url": s.target_url,
        "purpose": s.purpose,
        "status": s.status,
        "started_at": s.started_at.isoformat() if s.started_at else None,
        "completed_at": s.completed_at.isoformat() if s.completed_at else None,
        "created_at": s.created_at.isoformat(),
    }


@router.get("/website-adapters", response_model=ApiResponse[list[dict[str, Any]]])
def list_website_adapters(
    current_user: User = Depends(require_permissions(Permission.SYSTEM_READ)),
) -> ApiResponse[list[dict[str, Any]]]:
    items = [
        {
            "adapter_id": a.adapter_id,
            "display_name": a.display_name,
            "target_domain": a.target_domain,
            "layout_description": a.layout_description,
            "available": True,
        }
        for a in get_website_adapter_registry().list_adapters()
    ]
    return ok(items)


@router.get("/website-adapters/status", response_model=ApiResponse[dict[str, Any]])
def website_adapters_status(
    current_user: User = Depends(require_permissions(Permission.SYSTEM_READ)),
) -> ApiResponse[dict[str, Any]]:
    pw = PlaywrightBrowserService().health()
    adapters = [
        {
            "adapter_id": h.adapter_id,
            "target_domain": h.target_domain,
            "available": h.available,
            "status": h.status,
            "detail": h.detail,
        }
        for h in (
            a.get_interaction_status()
            for a in get_website_adapter_registry().list_adapters()
        )
    ]
    return ok({"playwright": pw, "adapters": adapters})


@router.post(
    "/cases/{case_id}/website-sessions",
    response_model=ApiResponse[dict[str, Any]],
    status_code=status.HTTP_201_CREATED,
)
def create_website_session(
    case_id: uuid.UUID,
    payload: WebsiteSessionCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=case_id,
        required_permission=Permission.EVIDENCE_CREATE,
        resource_type="website_session",
    )
    ws = WebsiteIntelligenceService(db).create_session(
        case_id=case_id,
        adapter_id=payload.adapter_id,
        target_url=payload.target_url,
        purpose=payload.purpose,
        actor_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    return ok(_serialize_session(ws), message="Website session created.")


@router.get("/cases/{case_id}/website-sessions", response_model=ApiResponse[dict[str, Any]])
def list_case_website_sessions(
    case_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=case_id,
        required_permission=Permission.EVIDENCE_READ,
        resource_type="website_session",
    )
    rows, total = WebsiteIntelligenceService(db).list_sessions_by_case(
        case_id=case_id, page=page, page_size=page_size
    )
    return paginated(
        [_serialize_session(r) for r in rows], total=total, page=page, page_size=page_size
    )


@router.get("/website-sessions/{session_id}", response_model=ApiResponse[dict[str, Any]])
def get_website_session(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    service = WebsiteIntelligenceService(db)
    ws = service.get_session(session_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=ws.case_id,
        required_permission=Permission.EVIDENCE_READ,
        resource_type="website_session",
        resource_id=ws.id,
    )
    return ok(_serialize_session(ws))


@router.post("/website-sessions/{session_id}/start", response_model=ApiResponse[dict[str, Any]])
def start_website_session(
    session_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    service = WebsiteIntelligenceService(db)
    ws = service.get_session(session_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=ws.case_id,
        required_permission=Permission.EVIDENCE_CREATE,
        resource_type="website_session",
        resource_id=ws.id,
    )
    ws = service.start_with_fixture_if_available(
        session=ws, actor_id=current_user.id, ip_address=get_client_ip(request)
    )
    return ok(_serialize_session(ws), message="Website session started.")


@router.post("/website-sessions/{session_id}/pause", response_model=ApiResponse[dict[str, Any]])
def pause_website_session(
    session_id: uuid.UUID,
    request: Request,
    payload: WebsiteSessionReasonRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    service = WebsiteIntelligenceService(db)
    ws = service.get_session(session_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=ws.case_id,
        required_permission=Permission.CONVERSATIONS_PAUSE,
        resource_type="website_session",
        resource_id=ws.id,
    )
    ws = service.transition(
        session=ws,
        target_status="paused",
        actor_id=current_user.id,
        reason=payload.reason if payload else "Paused by investigator.",
        ip_address=get_client_ip(request),
    )
    return ok(_serialize_session(ws))


@router.post("/website-sessions/{session_id}/resume", response_model=ApiResponse[dict[str, Any]])
def resume_website_session(
    session_id: uuid.UUID,
    request: Request,
    payload: WebsiteSessionReasonRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    service = WebsiteIntelligenceService(db)
    ws = service.get_session(session_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=ws.case_id,
        required_permission=Permission.CONVERSATIONS_RESUME,
        resource_type="website_session",
        resource_id=ws.id,
    )
    ws = service.transition(
        session=ws,
        target_status="running",
        actor_id=current_user.id,
        reason=payload.reason if payload else "Resumed by investigator.",
        ip_address=get_client_ip(request),
    )
    return ok(_serialize_session(ws))


@router.post("/website-sessions/{session_id}/stop", response_model=ApiResponse[dict[str, Any]])
def stop_website_session(
    session_id: uuid.UUID,
    request: Request,
    payload: WebsiteSessionReasonRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    service = WebsiteIntelligenceService(db)
    ws = service.get_session(session_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=ws.case_id,
        required_permission=Permission.CONVERSATIONS_STOP,
        resource_type="website_session",
        resource_id=ws.id,
    )
    ws = service.transition(
        session=ws,
        target_status="stopped",
        actor_id=current_user.id,
        reason=payload.reason if payload else "Stopped by investigator.",
        ip_address=get_client_ip(request),
    )
    return ok(_serialize_session(ws))


@router.get(
    "/website-sessions/{session_id}/events",
    response_model=ApiResponse[list[dict[str, Any]]],
)
def list_website_session_events(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[list[dict[str, Any]]]:
    service = WebsiteIntelligenceService(db)
    ws = service.get_session(session_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=ws.case_id,
        required_permission=Permission.EVIDENCE_READ,
        resource_type="website_session",
        resource_id=ws.id,
    )
    events = service.list_events(ws.id)
    return ok(
        [
            {
                "id": str(e.id),
                "event_type": e.event_type,
                "page_url": e.page_url,
                "detail": e.detail,
                "event_metadata": e.event_metadata,
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ]
    )


@router.get(
    "/website-sessions/{session_id}/evidence",
    response_model=ApiResponse[list[EvidenceResponse]],
)
def list_website_session_evidence(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[list[EvidenceResponse]]:
    service = WebsiteIntelligenceService(db)
    ws = service.get_session(session_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=ws.case_id,
        required_permission=Permission.EVIDENCE_READ,
        resource_type="website_session",
        resource_id=ws.id,
    )
    rows = service.list_session_evidence(ws.id)
    return ok([EvidenceResponse.model_validate(r) for r in rows])


@router.get(
    "/website-sessions/{session_id}/extracted-data",
    response_model=ApiResponse[list[dict[str, Any]]],
)
def list_website_session_extracted_data(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[list[dict[str, Any]]]:
    service = WebsiteIntelligenceService(db)
    ws = service.get_session(session_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=ws.case_id,
        required_permission=Permission.EVIDENCE_READ,
        resource_type="website_session",
        resource_id=ws.id,
    )
    rows = service.list_extractions(ws.id)
    return ok(
        [
            {
                "id": str(r.id),
                "evidence_id": str(r.evidence_id) if r.evidence_id else None,
                "adapter_id": r.adapter_id,
                "field_name": r.field_name,
                "extracted_value": r.extracted_value,
                "source_url": r.source_url,
                "source_page_title": r.source_page_title,
                "classification": r.classification,
                "validation_status": r.validation_status,
                "extracted_at": r.extracted_at.isoformat(),
            }
            for r in rows
        ]
    )
