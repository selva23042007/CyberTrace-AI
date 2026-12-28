"""Pydantic schemas for the Enterprise Agentic AI Intelligence Engine REST API."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class AgentRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID | None = None
    conversation_id: uuid.UUID | None = None
    agent_name: str
    agent_version: str
    execution_status: str
    input_reference: str | None = None
    output_data: dict[str, Any]
    error_message: str | None = None
    started_at: datetime
    completed_at: datetime | None = None


class IndicatorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    indicator_type: str
    normalized_value: str
    display_value: str
    classification: str
    confidence_score: float
    verification_status: str
    extracted_by_agent: str | None = None
    created_at: datetime


class RelationshipResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    source_indicator_id: uuid.UUID
    target_indicator_id: uuid.UUID
    relationship_type: str
    match_type: str
    confidence_score: float
    explanation: str
    review_status: str
    created_by_agent: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None
    reviewed_by: uuid.UUID | None = None


class ProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    profile_type: str
    display_name: str
    summary: str
    confidence_score: float
    verification_status: str
    created_at: datetime


class ReviewDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "rejected", "requires_revision", "pending"]
    comment: str = Field(default="", max_length=2000)


class ProviderStatusResponse(BaseModel):
    provider: str
    model: str | None = None
    is_configured: bool
    is_mock: bool
    timeout_seconds: int
    max_tokens: int
    temperature: float
    supported_future_adapters: list[str]
    note: str
