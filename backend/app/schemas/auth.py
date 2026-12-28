"""Authentication, session, and password-management schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


def validate_password_strength(value: str) -> str:
    """Enforce baseline password strength across creation, change, and reset."""
    if len(value) < 12:
        raise ValueError("Password must be at least 12 characters long.")
    has_upper = any(c.isupper() for c in value)
    has_lower = any(c.islower() for c in value)
    has_digit = any(c.isdigit() for c in value)
    if not (has_upper and has_lower and has_digit):
        raise ValueError(
            "Password must contain uppercase, lowercase, and numeric characters."
        )
    return value


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)
    totp_code: str | None = Field(default=None, min_length=6, max_length=10)
    recovery_code: str | None = Field(default=None, min_length=6, max_length=32)


class RefreshTokenRequest(BaseModel):
    refresh_token: str | None = Field(default=None, min_length=16, max_length=4096)


class TokenPairResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_in: int
    session_id: uuid.UUID
    csrf_token: str | None = None


class AuthenticatedUserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    is_active: bool
    is_verified: bool
    roles: list[str]
    permissions: list[str]
    session_id: uuid.UUID | None = None
    last_login_at: datetime | None = None
    created_at: datetime


class SessionSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    last_activity_at: datetime
    expires_at: datetime
    ip_address: str | None = None
    user_agent: str | None = None
    is_current: bool = False


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=12, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_strength(cls, value: str) -> str:
        return validate_password_strength(value)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=16, max_length=512)
    new_password: str = Field(..., min_length=12, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_strength(cls, value: str) -> str:
        return validate_password_strength(value)


class MFAEnrollResponse(BaseModel):
    """Returned ONCE during MFA enrollment; never exposed again after verification."""

    secret: str
    otpauth_uri: str
    recovery_codes: list[str]


class MFAVerifyRequest(BaseModel):
    totp_code: str = Field(..., min_length=6, max_length=10)


class MFADisableRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    totp_code: str | None = Field(default=None, min_length=6, max_length=10)
    recovery_code: str | None = Field(default=None, min_length=6, max_length=32)


class MFAStatusResponse(BaseModel):
    is_enabled: bool
    enrolled_at: datetime | None = None
    verified_at: datetime | None = None
    remaining_recovery_codes: int = 0
