"""User, role, and permission administration schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.schemas.auth import validate_password_strength


class UserCreateRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=160)
    password: str = Field(..., min_length=12, max_length=128)
    roles: list[str] = Field(default_factory=lambda: ["viewer"], min_length=1)
    is_active: bool = True

    @field_validator("password")
    @classmethod
    def check_password_complexity(cls, value: str) -> str:
        return validate_password_strength(value)


class UserUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    is_verified: bool | None = None


class UserStatusUpdateRequest(BaseModel):
    is_active: bool


class RoleAssignmentRequest(BaseModel):
    role_id: uuid.UUID


class RoleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str
    is_system: bool
    permissions: list[str] = Field(default_factory=list)


class PermissionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    permission_key: str
    description: str


class UserSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    is_active: bool
    is_verified: bool
    roles: list[str]
    last_login_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
