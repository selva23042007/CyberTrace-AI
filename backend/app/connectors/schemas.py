"""Standardized connector lifecycle states, normalized messages, and outbound models."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ConnectorState(StrEnum):
    NOT_CREATED = "not_created"
    NOT_CONFIGURED = "not_configured"
    AWAITING_AUTHORIZATION = "awaiting_authorization"
    CONFIGURED = "configured"
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    ERROR = "error"
    UNAVAILABLE = "unavailable"


class OutboundApprovalState(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    SENT = "sent"
    FAILED = "failed"


class NormalizedMessage(BaseModel):
    """Platform-independent immutable message envelope (external content is untrusted)."""

    model_config = ConfigDict(extra="forbid")

    platform: str
    connector_id: str
    external_message_id: str
    external_conversation_id: str
    sender_reference: str
    message_type: str = "text"
    content: str
    attachment_metadata: list[dict[str, Any]] = Field(default_factory=list)
    source_timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    received_timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    event_metadata: dict[str, Any] = Field(default_factory=dict)
    test_data_flag: bool = False


class ConnectorStatusInfo(BaseModel):
    """Secret-free operational metadata for a registered platform connector."""

    connector_id: str
    platform: str
    display_name: str
    version: str = "1.0.0"
    state: ConnectorState
    configured: bool
    sandbox_mode: bool = True
    is_live_verified: bool = False
    capabilities: list[str] = Field(default_factory=list)
    last_sync_at: datetime | None = None
    last_error_at: datetime | None = None
    last_error_detail: str | None = None
    detail: str = ""
    setup_requirements: str = ""


class OutboundSendResult(BaseModel):
    success: bool
    external_message_id: str | None = None
    detail: str = ""
    simulated: bool = False


class ConnectorEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    connected_account_id: str
    event_type: str
    external_event_id: str
    processing_status: str
    received_at: datetime
    processed_at: datetime | None = None
