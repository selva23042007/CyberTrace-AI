"""Authentication, session management, and password-reset endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import (
    AuthContext,
    get_auth_context,
    get_client_ip,
    get_current_user,
    verify_csrf_for_cookie_request,
)
from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationError
from app.core.responses import ok
from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import (
    AuthenticatedUserResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    MFADisableRequest,
    MFAEnrollResponse,
    MFAStatusResponse,
    MFAVerifyRequest,
    RefreshTokenRequest,
    ResetPasswordRequest,
    SessionSummaryResponse,
    TokenPairResponse,
)
from app.schemas.common import ApiResponse
from app.security.rate_limit import get_rate_limiter
from app.security.rbac import Permission, has_all_permissions, resolve_permissions
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _set_auth_cookies(response: Response, tokens: TokenPairResponse, settings: Settings) -> None:
    max_age = settings.jwt_refresh_token_expire_days * 86400
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=tokens.refresh_token,
        max_age=max_age,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite=settings.auth_cookie_samesite,
        domain=settings.auth_cookie_domain,
        path="/",
    )
    if tokens.csrf_token:
        response.set_cookie(
            key=settings.csrf_cookie_name,
            value=tokens.csrf_token,
            max_age=max_age,
            httponly=False,
            secure=settings.auth_cookie_secure,
            samesite=settings.auth_cookie_samesite,
            domain=settings.auth_cookie_domain,
            path="/",
        )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(settings.refresh_cookie_name, path="/")
    response.delete_cookie(settings.csrf_cookie_name, path="/")


def _to_auth_user(user: User, session_id: uuid.UUID | None = None) -> AuthenticatedUserResponse:
    role_names = user.role_names
    permissions = sorted(p.value for p in resolve_permissions(role_names))
    return AuthenticatedUserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        is_verified=user.is_verified,
        roles=role_names,
        permissions=permissions,
        session_id=session_id,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


def _check_rate_limit(key: str, *, max_requests: int, window_seconds: int) -> None:
    settings = get_settings()
    if settings.rate_limit_enabled:
        get_rate_limiter().check(key, max_requests=max_requests, window_seconds=window_seconds)


@router.post("/login", response_model=ApiResponse[TokenPairResponse])
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[TokenPairResponse]:
    client_ip = get_client_ip(request) or "unknown"
    _check_rate_limit(
        f"login:{client_ip}",
        max_requests=settings.rate_limit_login_max_attempts,
        window_seconds=settings.rate_limit_login_window_seconds,
    )
    _, tokens = AuthService(db).authenticate(
        email=payload.email,
        password=payload.password,
        totp_code=payload.totp_code,
        recovery_code=payload.recovery_code,
        ip_address=client_ip,
        user_agent=request.headers.get("User-Agent"),
    )
    _set_auth_cookies(response, tokens, settings)
    return ok(tokens, message="Authentication successful.")


@router.post("/refresh", response_model=ApiResponse[TokenPairResponse])
def refresh_tokens(
    request: Request,
    response: Response,
    payload: RefreshTokenRequest | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[TokenPairResponse]:
    client_ip = get_client_ip(request) or "unknown"
    _check_rate_limit(
        f"refresh:{client_ip}",
        max_requests=settings.rate_limit_refresh_max_attempts,
        window_seconds=60,
    )

    body_token = payload.refresh_token if payload else None
    cookie_token = request.cookies.get(settings.refresh_cookie_name)
    if body_token:
        raw_refresh = body_token
    elif cookie_token:
        # Enforce double-submit CSRF check when authenticating via browser cookie.
        verify_csrf_for_cookie_request(request)
        raw_refresh = cookie_token
    else:
        raise AuthenticationError("Refresh token is required.")

    tokens = AuthService(db).refresh(
        refresh_token=raw_refresh,
        ip_address=client_ip,
        user_agent=request.headers.get("User-Agent"),
    )
    _set_auth_cookies(response, tokens, settings)
    return ok(tokens, message="Token pair refreshed.")


@router.get("/me", response_model=ApiResponse[AuthenticatedUserResponse])
def get_me(ctx: AuthContext = Depends(get_auth_context)) -> ApiResponse[AuthenticatedUserResponse]:
    return ok(_to_auth_user(ctx.user, ctx.session.id if ctx.session else None))


@router.post("/logout", response_model=ApiResponse[dict[str, str]])
def logout(
    request: Request,
    response: Response,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[dict[str, str]]:
    if request.cookies.get(settings.refresh_cookie_name):
        verify_csrf_for_cookie_request(request)
    if ctx.session is not None:
        AuthService(db).revoke_session(
            session_id=ctx.session.id,
            actor=ctx.user,
            reason="user_logout",
            ip_address=get_client_ip(request),
            user_agent=request.headers.get("User-Agent"),
        )
    _clear_auth_cookies(response, settings)
    return ok({"status": "logged_out"}, message="Session revoked.")


@router.post("/logout-all", response_model=ApiResponse[dict[str, int]])
def logout_all(
    request: Request,
    response: Response,
    keep_current: bool = False,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[dict[str, int]]:
    revoked = AuthService(db).logout_all(
        actor=ctx.user,
        except_session_id=ctx.session.id if (keep_current and ctx.session) else None,
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )
    if not keep_current:
        _clear_auth_cookies(response, settings)
    return ok({"revoked_sessions": revoked}, message="Sessions revoked.")


@router.get("/sessions", response_model=ApiResponse[list[SessionSummaryResponse]])
def list_sessions(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ApiResponse[list[SessionSummaryResponse]]:
    if Permission.AUTH_MANAGE_SESSIONS not in resolve_permissions(ctx.user.role_names):
        return ok([])
    current_id = ctx.session.id if ctx.session else None
    sessions = AuthService(db).list_user_sessions(ctx.user.id)
    return ok(
        [
            SessionSummaryResponse(
                id=s.id,
                created_at=s.created_at,
                last_activity_at=s.last_activity_at,
                expires_at=s.expires_at,
                ip_address=s.ip_address,
                user_agent=s.user_agent,
                is_current=(s.id == current_id),
            )
            for s in sessions
        ]
    )


@router.delete(
    "/sessions/{session_id}",
    response_model=ApiResponse[dict[str, str]],
    status_code=status.HTTP_200_OK,
)
def revoke_single_session(
    session_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, str]]:
    AuthService(db).revoke_session(
        session_id=session_id,
        actor=current_user,
        reason="user_revoked_single",
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )
    return ok({"status": "revoked", "session_id": str(session_id)})


@router.post("/change-password", response_model=ApiResponse[dict[str, str]])
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, str]]:
    AuthService(db).change_password(
        user=ctx.user,
        current_password=payload.current_password,
        new_password=payload.new_password,
        current_session_id=ctx.session.id if ctx.session else None,
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )
    return ok(
        {"status": "password_updated"},
        message="Password updated and other sessions revoked.",
    )


@router.post("/forgot-password", response_model=ApiResponse[dict[str, str]])
@router.post("/password-reset/request", response_model=ApiResponse[dict[str, str]])
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[dict[str, str]]:
    client_ip = get_client_ip(request) or "unknown"
    _check_rate_limit(
        f"reset:{client_ip}",
        max_requests=settings.rate_limit_reset_max_attempts,
        window_seconds=300,
    )
    AuthService(db).request_password_reset(
        email=payload.email,
        ip_address=client_ip,
        user_agent=request.headers.get("User-Agent"),
    )
    return ok(
        {"status": "accepted"},
        message="If an active account matches that email, a reset instruction was dispatched.",
    )


@router.post("/reset-password", response_model=ApiResponse[dict[str, str]])
@router.post("/password-reset/confirm", response_model=ApiResponse[dict[str, str]])
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[dict[str, str]]:
    client_ip = get_client_ip(request) or "unknown"
    _check_rate_limit(
        f"reset:{client_ip}",
        max_requests=settings.rate_limit_reset_max_attempts,
        window_seconds=300,
    )
    AuthService(db).reset_password(
        raw_token=payload.token,
        new_password=payload.new_password,
        ip_address=client_ip,
        user_agent=request.headers.get("User-Agent"),
    )
    return ok({"status": "password_reset"}, message="Password reset complete. Sign in again.")


@router.post("/sessions/cleanup", response_model=ApiResponse[dict[str, int]])
def cleanup_expired_sessions(
    older_than_days: int = 0,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, int]]:
    from app.core.exceptions import AuthorizationError

    if not has_all_permissions(current_user.role_names, (Permission.USERS_MANAGE_ROLES,)):
        raise AuthorizationError("Only administrators may purge expired sessions.")
    deleted = AuthService(db).cleanup_expired_sessions(
        actor=current_user, older_than_days=max(0, older_than_days)
    )
    return ok({"deleted_sessions": deleted})


@router.get("/mfa/status", response_model=ApiResponse[MFAStatusResponse])
def mfa_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[MFAStatusResponse]:
    return ok(AuthService(db).get_mfa_status(current_user.id))


@router.post("/mfa/enroll", response_model=ApiResponse[MFAEnrollResponse])
def mfa_enroll(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[MFAEnrollResponse]:
    result = AuthService(db).enroll_mfa(
        user=current_user,
        ip_address=get_client_ip(request),
    )
    return ok(result, message="MFA enrollment created. Verify with a TOTP code to activate.")


@router.post("/mfa/verify", response_model=ApiResponse[dict[str, str]])
def mfa_verify(
    payload: MFAVerifyRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[dict[str, str]]:
    _check_rate_limit(
        f"mfa:{current_user.id}",
        max_requests=settings.mfa_rate_limit_max_attempts,
        window_seconds=settings.mfa_rate_limit_window_seconds,
    )
    AuthService(db).verify_and_enable_mfa(
        user=current_user,
        totp_code=payload.totp_code,
        ip_address=get_client_ip(request),
    )
    return ok({"status": "mfa_enabled"}, message="MFA enabled.")


@router.post("/mfa/disable", response_model=ApiResponse[dict[str, str]])
def mfa_disable(
    payload: MFADisableRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[dict[str, str]]:
    _check_rate_limit(
        f"mfa:{current_user.id}",
        max_requests=settings.mfa_rate_limit_max_attempts,
        window_seconds=settings.mfa_rate_limit_window_seconds,
    )
    AuthService(db).disable_mfa(
        user=current_user,
        current_password=payload.current_password,
        totp_code=payload.totp_code,
        recovery_code=payload.recovery_code,
        ip_address=get_client_ip(request),
    )
    return ok({"status": "mfa_disabled"}, message="MFA disabled.")
