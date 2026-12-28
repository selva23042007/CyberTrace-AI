"""Secured REST API endpoints for the Agentic AI Intelligence Engine."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.agents.base import ModelConfigService
from app.api.deps import (
    authorize_nested_case_resource,
    get_client_ip,
    get_current_user,
    require_permissions,
)
from app.core.exceptions import NotFoundError
from app.core.responses import ok, paginated
from app.database.session import get_db
from app.models.conversation import Conversation
from app.models.intelligence import Indicator, Relationship
from app.models.user import User
from app.schemas.ai import (
    AgentRunResponse,
    IndicatorResponse,
    ProfileResponse,
    ProviderStatusResponse,
    RelationshipResponse,
    ReviewDecisionRequest,
)
from app.schemas.common import ApiResponse
from app.security.rbac import Permission
from app.services.ai_orchestration_service import AIOrchestrationService

router = APIRouter(prefix="/ai", tags=["AI Intelligence"])


@router.get("/provider/status", response_model=ApiResponse[ProviderStatusResponse])
def get_provider_status(
    current_user: User = Depends(require_permissions(Permission.SYSTEM_READ)),
) -> ApiResponse[ProviderStatusResponse]:
    summary = ModelConfigService().status_summary()
    return ok(ProviderStatusResponse.model_validate(summary))


@router.post("/cases/{case_id}/analyze", response_model=ApiResponse[AgentRunResponse])
async def analyze_case(
    case_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[AgentRunResponse]:
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=case_id,
        required_permission=Permission.INDICATORS_MANAGE,
        resource_type="agent_run",
    )
    run = await AIOrchestrationService(db).run_analysis(
        case_id=case_id,
        actor_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    return ok(
        AgentRunResponse.model_validate(run),
        message="AI analysis completed; review pending.",
    )


@router.post(
    "/conversations/{conversation_id}/analyze",
    response_model=ApiResponse[AgentRunResponse],
)
async def analyze_conversation(
    conversation_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[AgentRunResponse]:
    conv = db.get(Conversation, conversation_id)
    if conv is None:
        raise NotFoundError("Conversation not found.")
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=conv.case_id,
        required_permission=Permission.INDICATORS_MANAGE,
        resource_type="conversation",
        resource_id=conv.id,
    )
    run = await AIOrchestrationService(db).run_analysis(
        case_id=conv.case_id,
        conversation_id=conv.id,
        actor_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    return ok(
        AgentRunResponse.model_validate(run),
        message="Conversation analysis completed; review pending.",
    )


@router.get("/runs/{run_id}", response_model=ApiResponse[AgentRunResponse])
def get_agent_run(
    run_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[AgentRunResponse]:
    service = AIOrchestrationService(db)
    run = service.get_run(run_id)
    if run.case_id is not None:
        authorize_nested_case_resource(
            db,
            user=current_user,
            case_id=run.case_id,
            required_permission=Permission.INDICATORS_READ,
            resource_type="agent_run",
            resource_id=run.id,
        )
    return ok(AgentRunResponse.model_validate(run))


@router.get("/cases/{case_id}/runs", response_model=ApiResponse[dict[str, Any]])
def list_case_runs(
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
        required_permission=Permission.INDICATORS_READ,
        resource_type="agent_run",
    )
    rows, total = AIOrchestrationService(db).list_runs_by_case(
        case_id=case_id, page=page, page_size=page_size
    )
    return paginated(
        [AgentRunResponse.model_validate(r).model_dump(mode="json") for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/cases/{case_id}/indicators", response_model=ApiResponse[dict[str, Any]])
def list_case_indicators(
    case_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=case_id,
        required_permission=Permission.INDICATORS_READ,
        resource_type="indicator",
    )
    rows, total = AIOrchestrationService(db).list_indicators_by_case(
        case_id=case_id, page=page, page_size=page_size
    )
    return paginated(
        [IndicatorResponse.model_validate(i).model_dump(mode="json") for i in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/cases/{case_id}/relationships", response_model=ApiResponse[dict[str, Any]])
def list_case_relationships(
    case_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=case_id,
        required_permission=Permission.RELATIONSHIPS_READ,
        resource_type="relationship",
    )
    rows, total = AIOrchestrationService(db).list_relationships_by_case(
        case_id=case_id, page=page, page_size=page_size
    )
    return paginated(
        [RelationshipResponse.model_validate(r).model_dump(mode="json") for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/cases/{case_id}/profiles", response_model=ApiResponse[dict[str, Any]])
def list_case_profiles(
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
        required_permission=Permission.PROFILES_READ,
        resource_type="profile",
    )
    rows, total = AIOrchestrationService(db).list_profiles_by_case(
        case_id=case_id, page=page, page_size=page_size
    )
    return paginated(
        [ProfileResponse.model_validate(p).model_dump(mode="json") for p in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/relationships/{relationship_id}/review",
    response_model=ApiResponse[RelationshipResponse],
)
def review_relationship(
    relationship_id: uuid.UUID,
    payload: ReviewDecisionRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[RelationshipResponse]:
    rel = db.get(Relationship, relationship_id)
    if rel is None:
        raise NotFoundError("Relationship not found.")
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=rel.case_id,
        required_permission=Permission.RELATIONSHIPS_REVIEW,
        resource_type="relationship",
        resource_id=rel.id,
    )
    updated = AIOrchestrationService(db).review_relationship(
        relationship=rel,
        decision=payload.decision,
        reviewer_id=current_user.id,
        comment=payload.comment,
        ip_address=get_client_ip(request),
    )
    return ok(RelationshipResponse.model_validate(updated), message="Relationship reviewed.")


@router.post(
    "/indicators/{indicator_id}/review",
    response_model=ApiResponse[IndicatorResponse],
)
def review_indicator(
    indicator_id: uuid.UUID,
    payload: ReviewDecisionRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[IndicatorResponse]:
    ind = db.get(Indicator, indicator_id)
    if ind is None:
        raise NotFoundError("Indicator not found.")
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=ind.case_id,
        required_permission=Permission.INDICATORS_MANAGE,
        resource_type="indicator",
        resource_id=ind.id,
    )
    updated = AIOrchestrationService(db).review_indicator(
        indicator=ind,
        decision=payload.decision,
        reviewer_id=current_user.id,
        comment=payload.comment,
        ip_address=get_client_ip(request),
    )
    return ok(IndicatorResponse.model_validate(updated), message="Indicator reviewed.")
