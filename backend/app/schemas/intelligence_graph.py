"""Pydantic schemas for the Intelligence Graph, Correlation, and Fraud Pattern APIs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class GraphNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    node_type: Literal[
        "case",
        "connected_account",
        "conversation",
        "message",
        "indicator",
        "profile",
        "evidence",
    ]
    label: str
    source_table: str
    source_id: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class GraphEdge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    source: str
    target: str
    edge_type: str
    label: str
    match_type: str | None = None
    review_status: str | None = None
    confidence_score: float | None = Field(default=None, ge=0.0, le=1.0)
    source_table: str
    source_id: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class GraphSummary(BaseModel):
    total_nodes: int
    total_edges: int
    indicators_count: int
    conversations_count: int
    exact_matches: int
    similarity_candidates: int
    contradictions_count: int
    pending_reviews: int
    truncated: bool = False


class GraphResponse(BaseModel):
    case_id: uuid.UUID
    summary: GraphSummary
    nodes: list[GraphNode]
    edges: list[GraphEdge]


class IndicatorSourceDetail(BaseModel):
    id: uuid.UUID
    indicator_id: uuid.UUID
    message_id: uuid.UUID
    conversation_id: uuid.UUID
    source_excerpt: str
    extraction_method: str
    message_sent_at: datetime
    sender_type: str
    created_at: datetime


class RelationshipDetailResponse(BaseModel):
    id: uuid.UUID
    case_id: uuid.UUID
    source_indicator_id: uuid.UUID
    target_indicator_id: uuid.UUID
    source_display_value: str
    target_display_value: str
    source_indicator_type: str
    target_indicator_type: str
    relationship_type: str
    match_type: str
    confidence_score: float
    explanation: str
    review_status: str
    created_by_agent: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None
    reviewed_by: uuid.UUID | None = None
    supporting_sources: list[IndicatorSourceDetail] = Field(default_factory=list)
    contradicting_evidence: list[str] = Field(default_factory=list)
    review_history: list[dict[str, Any]] = Field(default_factory=list)


class FraudPatternCandidate(BaseModel):
    pattern_id: str
    case_id: uuid.UUID
    category: str
    title: str
    observed_indicators: list[str] = Field(default_factory=list)
    relevant_message_ids: list[str] = Field(default_factory=list)
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradicting_evidence: list[str] = Field(default_factory=list)
    matched_signals: list[str] = Field(default_factory=list)
    directly_observed: list[str] = Field(default_factory=list)
    unverified_claims: list[str] = Field(default_factory=list)
    ai_interpretation: str
    confidence_assessment: float = Field(..., ge=0.0, le=1.0)
    unresolved_questions: list[str] = Field(default_factory=list)
    review_status: str = "pending_review"
    review_required: bool = True
    review_history: list[dict[str, Any]] = Field(default_factory=list)


class PatternReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: uuid.UUID
    decision: Literal["approved", "rejected", "requires_revision", "pending"]
    comment: str = Field(default="", max_length=2000)


class CorrelationExecutionResponse(BaseModel):
    correlation_run_id: uuid.UUID
    case_id: uuid.UUID
    agent_version: str
    candidates_evaluated: int
    relationships_persisted: int
    exact_matches: int
    similarity_candidates: int
    contradictions_detected: int
