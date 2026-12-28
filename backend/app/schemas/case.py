"""Pydantic v2 request and response schemas for Enterprise Case Management."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import (
    CaseMemberRole,
    CaseNoteType,
    CasePriority,
    CaseSeverity,
    CaseStatus,
)


def _strip_required(value: str, field_name: str, *, min_len: int = 1) -> str:
    cleaned = value.strip()
    if len(cleaned) < min_len:
        raise ValueError(f"{field_name} must be at least {min_len} non-whitespace characters.")
    return cleaned


class UserBriefResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str


class CaseTagResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str
    created_at: datetime


class CaseMemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    user_id: uuid.UUID
    member_role: str
    access_level: str
    is_active: bool
    added_by: uuid.UUID | None = None
    added_at: datetime
    removed_at: datetime | None = None
    user: UserBriefResponse | None = None


class CaseCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(default="", max_length=10_000)
    case_type: str = Field(..., min_length=2, max_length=80)
    priority: CasePriority = CasePriority.MEDIUM
    severity: CaseSeverity = CaseSeverity.MEDIUM
    assigned_to: uuid.UUID | None = None

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        return _strip_required(value, "title", min_len=3)

    @field_validator("case_type")
    @classmethod
    def clean_type(cls, value: str) -> str:
        return _strip_required(value, "case_type", min_len=2)

    @field_validator("description")
    @classmethod
    def clean_desc(cls, value: str) -> str:
        return value.strip()


class CaseUpdateRequest(BaseModel):
    """Permitted metadata updates ONLY (status/created_by/created_at cannot be modified here)."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(..., ge=1, description="Optimistic concurrency version token.")
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=10_000)
    case_type: str | None = Field(default=None, min_length=2, max_length=80)
    priority: CasePriority | None = None
    severity: CaseSeverity | None = None

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str | None) -> str | None:
        return _strip_required(value, "title", min_len=3) if value is not None else None

    @field_validator("case_type")
    @classmethod
    def clean_type(cls, value: str | None) -> str | None:
        return _strip_required(value, "case_type", min_len=2) if value is not None else None


class CaseAssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assignee_id: uuid.UUID
    reason: str = Field(default="", max_length=1000)


class CaseMemberAddRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: uuid.UUID
    member_role: CaseMemberRole = CaseMemberRole.INVESTIGATOR


class CaseStatusChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_status: CaseStatus
    reason: str = Field(default="", max_length=2000)
    version: int | None = Field(default=None, ge=1)


class CaseReasonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(..., min_length=3, max_length=2000)
    version: int | None = Field(default=None, ge=1)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str) -> str:
        return _strip_required(value, "reason", min_len=3)


class CaseNoteCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(..., min_length=1, max_length=10_000)
    note_type: CaseNoteType = CaseNoteType.GENERAL
    is_internal: bool = True

    @field_validator("content")
    @classmethod
    def clean_content(cls, value: str) -> str:
        return _strip_required(value, "content", min_len=1)


class CaseNoteUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(..., min_length=1, max_length=10_000)
    note_type: CaseNoteType | None = None

    @field_validator("content")
    @classmethod
    def clean_content(cls, value: str) -> str:
        return _strip_required(value, "content", min_len=1)


class CaseNoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    author_id: uuid.UUID
    note_type: str
    content: str
    is_internal: bool
    edited_by: uuid.UUID | None = None
    is_deleted: bool
    created_at: datetime
    updated_at: datetime


class CaseTagAddRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=2, max_length=64)
    description: str = Field(default="", max_length=255)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return _strip_required(value, "name", min_len=2).lower()


class CaseStatusHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    previous_status: str | None = None
    new_status: str
    changed_by: uuid.UUID | None = None
    reason: str
    changed_at: datetime


class CaseAssignmentHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    previous_assignee_id: uuid.UUID | None = None
    new_assignee_id: uuid.UUID | None = None
    assigned_by: uuid.UUID | None = None
    reason: str
    assigned_at: datetime


class CaseActivityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    actor_id: uuid.UUID | None = None
    activity_type: str
    description: str
    metadata: dict[str, Any] = Field(default_factory=dict, validation_alias="metadata_json")
    created_at: datetime


class CaseSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_reference: str
    title: str
    case_type: str
    priority: str
    severity: str
    status: str
    created_by: uuid.UUID
    assigned_to: uuid.UUID | None = None
    version: int
    created_at: datetime
    updated_at: datetime
    tags: list[CaseTagResponse] = Field(default_factory=list)


class CaseDetailResponse(CaseSummaryResponse):
    description: str
    opened_at: datetime | None = None
    closed_at: datetime | None = None
    archived_at: datetime | None = None
    closure_reason: str | None = None
    creator: UserBriefResponse | None = None
    assignee: UserBriefResponse | None = None
    active_members: list[CaseMemberResponse] = Field(default_factory=list)
    available_actions: list[str] = Field(default_factory=list)
