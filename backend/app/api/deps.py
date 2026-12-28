"""FastAPI dependencies for session-verified auth, RBAC, case isolation, and CSRF."""

from __future__ import annotations

import hmac
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError, AuthorizationError, NotFoundError
from app.database.session import get_db
from app.models.auth import AuthenticationSession
from app.models.case import Case
from app.models.enums import CaseAccessLevel
from app.models.user import User
from app.repositories.auth_repository import AuthSessionRepository
from app.repositories.case_repository import CaseRepository
from app.repositories.user_repository import UserRepository
from app.security.jwt import decode_and_verify_token
from app.security.rbac import Permission, has_all_permissions

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthContext:
    user: User
    session: AuthenticationSession | None


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def get_client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def get_auth_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthContext:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Bearer authentication token is required.")

    payload = decode_and_verify_token(credentials.credentials, expected_type="access")
    user = UserRepository(db).get_by_id(uuid.UUID(payload.subject))
    if user is None or not user.is_active:
        raise AuthenticationError("Authenticated user account is unavailable or disabled.")

    session_record: AuthenticationSession | None = None
    if payload.session_id is not None:
        session_record = AuthSessionRepository(db).get_by_id(uuid.UUID(payload.session_id))
        if (
            session_record is None
            or session_record.user_id != user.id
            or session_record.revoked_at is not None
            or _ensure_utc(session_record.expires_at) <= datetime.now(UTC)
        ):
            raise AuthenticationError("Authentication session is expired or revoked.")

    return AuthContext(user=user, session=session_record)


def get_current_user(ctx: AuthContext = Depends(get_auth_context)) -> User:
    return ctx.user


def require_permissions(*required: Permission) -> Callable[..., User]:
    """Dependency factory enforcing deny-by-default server-side RBAC permissions."""

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if not has_all_permissions(current_user.role_names, required):
            raise AuthorizationError("You do not have permission to perform this action.")
        return current_user

    return _checker


def require_case_access(
    *,
    required_permission: Permission = Permission.CASES_READ,
    allowed_levels: frozenset[CaseAccessLevel] | None = None,
) -> Callable[..., Case]:
    """Enforce RBAC permission AND explicit per-case isolation (prevents UUID guessing)."""

    def _checker(
        case_id: uuid.UUID,
        current_user: User = Depends(require_permissions(required_permission)),
        db: Session = Depends(get_db),
    ) -> Case:
        repo = CaseRepository(db)
        case = repo.get_by_id(case_id)
        if case is None:
            raise NotFoundError("Case not found.")

        # Explicit administrative / view_all oversight policy.
        if (
            "admin" in current_user.role_names
            or has_all_permissions(current_user.role_names, (Permission.CASES_VIEW_ALL,))
        ):
            return case

        if case.created_by == current_user.id or case.assigned_to == current_user.id:
            return case

        member = repo.get_member(case_id, current_user.id)
        if member is None or not member.is_active:
            raise AuthorizationError("You are not authorized to access this case.")
        if (
            allowed_levels is not None
            and CaseAccessLevel(member.access_level) not in allowed_levels
        ):
            raise AuthorizationError("Insufficient case-level access for this operation.")
        return case

    return _checker


def verify_csrf_for_cookie_request(request: Request) -> None:
    """Validate double-submit CSRF header when authenticating via refresh cookie."""
    settings = get_settings()
    csrf_cookie = request.cookies.get(settings.csrf_cookie_name)
    csrf_header = request.headers.get(settings.csrf_header_name)
    if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
        raise AuthorizationError("CSRF token validation failed.")


def authorize_nested_case_resource(
    db: Session,
    *,
    user: User,
    case_id: uuid.UUID,
    required_permission: Permission,
    resource_type: str,
    resource_id: uuid.UUID | None = None,
    hide_existence: bool = True,
) -> Case:
    """Centralized authorization helper for nested case resources.

    Protects conversations, messages, indicators, relationships, profiles,
    evidence, approvals, and reports against IDOR and cross-case access.
    Records `security.access_denied` in audit_logs on denial.
    """
    from app.services.audit_service import AuditService

    if not has_all_permissions(user.role_names, (required_permission,)):
        AuditService(db).record(
            action="security.access_denied",
            outcome="denied",
            actor_user_id=user.id,
            actor_email=user.email,
            case_id=case_id,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id else None,
            metadata={"reason": "missing_permission", "required": required_permission.value},
        )
        db.commit()
        raise AuthorizationError("You do not have permission to perform this action.")

    repo = CaseRepository(db)
    case = repo.get_by_id(case_id)
    if case is None:
        raise NotFoundError("Resource not found.")

    if (
        "admin" in user.role_names
        or has_all_permissions(user.role_names, (Permission.CASES_VIEW_ALL,))
        or case.created_by == user.id
        or case.assigned_to == user.id
    ):
        return case

    member = repo.get_member(case_id, user.id, active_only=True)
    if member is not None:
        return case

    AuditService(db).record(
        action="security.access_denied",
        outcome="denied",
        actor_user_id=user.id,
        actor_email=user.email,
        case_id=case_id,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id else None,
        metadata={"reason": "not_case_member"},
    )
    db.commit()
    if hide_existence:
        raise NotFoundError("Resource not found.")
    raise AuthorizationError("You are not authorized to access this resource.")
