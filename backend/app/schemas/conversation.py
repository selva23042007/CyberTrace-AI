"""Pydantic schemas for Conversations, preserved Messages, and Lifecycle Controls."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import ConversationStatus, SenderType


class ConversationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connected_account_id: uuid.UUID
    external_conversation_id: str = Field(..., min_length=1, max_length=160)

    @field_validator("external_conversation_id")
    @classmethod
    def strip_ext_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("external_conversation_id cannot be empty.")
        return cleaned


class ConversationUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_status: ConversationStatus | None = None
    reason: str = Field(default="", max_length=1000)


class ConversationControlRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(default="", max_length=1000)


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    connected_account_id: uuid.UUID
    external_conversation_id: str
    conversation_status: str
    started_at: datetime
    last_message_at: datetime | None = None
    created_at: datetime


class MessageCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    external_message_id: str = Field(..., min_length=1, max_length=160)
    sender_type: SenderType
    sender_external_id: str | None = Field(default=None, max_length=160)
    message_content: str = Field(..., min_length=1, max_length=16_000)
    message_type: str = Field(default="text", min_length=1, max_length=32)
    sent_at: datetime
    source_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("external_message_id", "message_content")
    @classmethod
    def strip_nonempty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value must not be empty.")
        return cleaned


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    external_message_id: str
    sender_type: str
    sender_external_id: str | None = None
    message_content: str
    message_type: str
    sent_at: datetime
    received_at: datetime
    source_metadata: dict[str, Any]
