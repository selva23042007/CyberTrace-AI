"""Secured REST API endpoints for Intelligence Graph, Correlation, and Fraud Patterns."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import authorize_nested_case_resource, get_client_ip, get_current_user
from app.core.exceptions import NotFoundError
from app.core.responses import ok, paginated
from app.database.session import get_db
from app.models.intelligence import Indicator, Relationship
from app.models.user import User
from app.schemas.ai import RelationshipResponse, ReviewDecisionRequest
from app.schemas.common import ApiResponse
from app.schemas.intelligence_graph import (
    CorrelationExecutionResponse,
    FraudPatternCandidate,
    GraphResponse,
    IndicatorSourceDetail,
    PatternReviewRequest,
    RelationshipDetailResponse,
)
from app.security.rbac import Permission
from app.services.ai_orchestration_service import AIOrchestrationService
from app.services.fraud_pattern_service import FraudPatternAnalysisService
from app.services.graph_service import (
    DEFAULT_MAX_EDGES,
    DEFAULT_MAX_NODES,
    IntelligenceGraphService,
)

router = APIRouter(prefix="/intelligence", tags=["Intelligence Graph"])


@router.get("/cases/{case_id}/graph", response_model=ApiResponse[GraphResponse])
def get_case_graph(
    case_id: uuid.UUID,
    indicator_type: str | None = Query(default=None),
    relationship_type: str | None = Query(default=None),
    review_status: str | None = Query(default=None),
    min_confidence: float = Query(default=0.0, ge=0.0, le=1.0),
    max_confidence: float = Query(default=1.0, ge=0.0, le=1.0),
    max_nodes: int = Query(default=DEFAULT_MAX_NODES, ge=10, le=1000),
    max_edges: int = Query(default=DEFAULT_MAX_EDGES, ge=10, le=2000),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[GraphResponse]:
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=case_id,
        required_permission=Permission.INDICATORS_READ,
        resource_type="intelligence_graph",
    )
    graph = IntelligenceGraphService(db).build_case_graph(
        case_id=case_id,
        indicator_type=indicator_type,
        relationship_type=relationship_type,
        review_status=review_status,
        min_confidence=min_confidence,
        max_confidence=max_confidence,
        max_nodes=max_nodes,
        max_edges=max_edges,
    )
    return ok(graph)


@router.get("/cases/{case_id}/nodes", response_model=ApiResponse[dict[str, Any]])
def list_graph_nodes(
    case_id: uuid.UUID,
    node_type: str | None = Query(default=None),
    indicator_type: str | None = Query(default=None),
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
        resource_type="intelligence_graph",
    )
    graph = IntelligenceGraphService(db).build_case_graph(
        case_id=case_id,
        indicator_type=indicator_type,
    )
    nodes = graph.nodes
    if node_type:
        nodes = [n for n in nodes if n.node_type == node_type.strip().lower()]
    total = len(nodes)
    start = (page - 1) * page_size
    chunk = [n.model_dump(mode="json") for n in nodes[start : start + page_size]]
    return paginated(chunk, total=total, page=page, page_size=page_size)


@router.get("/cases/{case_id}/edges", response_model=ApiResponse[dict[str, Any]])
def list_graph_edges(
    case_id: uuid.UUID,
    edge_type: str | None = Query(default=None),
    review_status: str | None = Query(default=None),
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
        resource_type="intelligence_graph",
    )
    graph = IntelligenceGraphService(db).build_case_graph(
        case_id=case_id,
        review_status=review_status,
    )
    edges = graph.edges
    if edge_type:
        edges = [e for e in edges if e.edge_type == edge_type.strip()]
    total = len(edges)
    start = (page - 1) * page_size
    chunk = [e.model_dump(mode="json") for e in edges[start : start + page_size]]
    return paginated(chunk, total=total, page=page, page_size=page_size)


@router.get("/cases/{case_id}/correlations", response_model=ApiResponse[dict[str, Any]])
def list_case_correlations(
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


@router.get(
    "/cases/{case_id}/patterns",
    response_model=ApiResponse[list[FraudPatternCandidate]],
)
def list_case_patterns(
    case_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[list[FraudPatternCandidate]]:
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=case_id,
        required_permission=Permission.INDICATORS_READ,
        resource_type="fraud_pattern",
    )
    patterns = FraudPatternAnalysisService(db).analyze_case_patterns(case_id)
    return ok(patterns)


@router.get(
    "/indicators/{indicator_id}/sources",
    response_model=ApiResponse[list[IndicatorSourceDetail]],
)
def get_indicator_sources(
    indicator_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[list[IndicatorSourceDetail]]:
    ind = db.get(Indicator, indicator_id)
    if ind is None:
        raise NotFoundError("Indicator not found.")
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=ind.case_id,
        required_permission=Permission.INDICATORS_READ,
        resource_type="indicator",
        resource_id=ind.id,
    )
    sources = IntelligenceGraphService(db).get_indicator_sources(ind.id)
    return ok(sources)


@router.get(
    "/relationships/{relationship_id}",
    response_model=ApiResponse[RelationshipDetailResponse],
)
def get_relationship_detail(
    relationship_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[RelationshipDetailResponse]:
    rel = db.get(Relationship, relationship_id)
    if rel is None:
        raise NotFoundError("Relationship not found.")
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=rel.case_id,
        required_permission=Permission.RELATIONSHIPS_READ,
        resource_type="relationship",
        resource_id=rel.id,
    )
    detail = IntelligenceGraphService(db).get_relationship_detail(rel.id)
    return ok(detail)


@router.post(
    "/cases/{case_id}/correlate",
    response_model=ApiResponse[CorrelationExecutionResponse],
)
def trigger_case_correlation(
    case_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[CorrelationExecutionResponse]:
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=case_id,
        required_permission=Permission.INDICATORS_MANAGE,
        resource_type="correlation_run",
    )
    res = IntelligenceGraphService(db).run_cross_conversation_correlation(
        case_id=case_id,
        actor_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    return ok(res, message="Cross-conversation correlation completed.")


@router.post(
    "/relationships/{relationship_id}/review",
    response_model=ApiResponse[RelationshipResponse],
)
def review_intelligence_relationship(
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
    "/patterns/{pattern_id}/review",
    response_model=ApiResponse[dict[str, Any]],
)
def review_fraud_pattern(
    pattern_id: str,
    payload: PatternReviewRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=payload.case_id,
        required_permission=Permission.RELATIONSHIPS_REVIEW,
        resource_type="fraud_pattern",
    )
    result = FraudPatternAnalysisService(db).review_pattern(
        case_id=payload.case_id,
        pattern_id=pattern_id,
        decision=payload.decision,
        reviewer_id=current_user.id,
        comment=payload.comment,
        ip_address=get_client_ip(request),
    )
    return ok(result, message="Fraud pattern review recorded.")
