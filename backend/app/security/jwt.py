"""JWT access and refresh token creation and strict verification with session binding."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import jwt
from jwt import InvalidTokenError

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError

TokenType = Literal["access", "refresh"]


@dataclass(frozen=True)
class TokenPayload:
    subject: str
    session_id: str | None
    token_type: TokenType
    jti: str
    roles: tuple[str, ...]
    issued_at: datetime
    expires_at: datetime


def _create_token(
    *,
    subject: str,
    token_type: TokenType,
    expires_delta: timedelta,
    session_id: uuid.UUID | None = None,
    roles: list[str] | None = None,
) -> tuple[str, int, datetime]:
    settings = get_settings()
    now = datetime.now(UTC)
    exp = now + expires_delta
    claims: dict[str, Any] = {
        "sub": subject,
        "type": token_type,
        "jti": str(uuid.uuid4()),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    if session_id is not None:
        claims["sid"] = str(session_id)
    if token_type == "access":  # noqa: S105
        claims["roles"] = list(roles or [])

    encoded = jwt.encode(
        claims,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    return encoded, int(expires_delta.total_seconds()), exp


def create_access_token(
    *,
    user_id: uuid.UUID,
    roles: list[str],
    session_id: uuid.UUID | None = None,
) -> tuple[str, int]:
    settings = get_settings()
    token, expires_in, _ = _create_token(
        subject=str(user_id),
        session_id=session_id,
        token_type="access",  # noqa: S106
        expires_delta=timedelta(minutes=settings.jwt_access_token_expire_minutes),
        roles=roles,
    )
    return token, expires_in


def create_refresh_token(
    *,
    user_id: uuid.UUID,
    session_id: uuid.UUID | None = None,
) -> tuple[str, int, datetime]:
    settings = get_settings()
    return _create_token(
        subject=str(user_id),
        session_id=session_id,
        token_type="refresh",  # noqa: S106
        expires_delta=timedelta(days=settings.jwt_refresh_token_expire_days),
    )


def decode_and_verify_token(token: str, *, expected_type: TokenType) -> TokenPayload:
    """Strictly validate signature, algorithm, issuer, audience, expiry, and token type."""
    settings = get_settings()
    try:
        raw: dict[str, Any] = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={"require": ["sub", "type", "jti", "iss", "aud", "iat", "exp"]},
        )
    except InvalidTokenError as exc:
        raise AuthenticationError("Invalid or expired authentication token.") from exc

    token_type = raw.get("type")
    if token_type != expected_type:
        raise AuthenticationError(f"Expected {expected_type} token.")

    subject = str(raw["sub"])
    try:
        uuid.UUID(subject)
    except ValueError as exc:
        raise AuthenticationError("Malformed token subject identifier.") from exc

    sid_raw = raw.get("sid")
    sid_str: str | None = None
    if sid_raw is not None:
        sid_str = str(sid_raw)
        try:
            uuid.UUID(sid_str)
        except ValueError as exc:
            raise AuthenticationError("Malformed session identifier in token.") from exc

    return TokenPayload(
        subject=subject,
        session_id=sid_str,
        token_type=token_type,
        jti=str(raw["jti"]),
        roles=tuple(str(r) for r in raw.get("roles", [])),
        issued_at=datetime.fromtimestamp(int(raw["iat"]), tz=UTC),
        expires_at=datetime.fromtimestamp(int(raw["exp"]), tz=UTC),
    )
