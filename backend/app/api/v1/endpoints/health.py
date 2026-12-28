"""Liveness and readiness operational health endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.responses import ok
from app.database.session import get_db
from app.schemas.common import ApiResponse
from app.schemas.health import LivenessResponse, ReadinessResponse
from app.security.rate_limit import get_rate_limiter
from app.services.health_service import get_liveness, get_readiness

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("/live", response_model=ApiResponse[LivenessResponse])
def liveness_probe(
    settings: Settings = Depends(get_settings),
) -> ApiResponse[LivenessResponse]:
    """Lightweight liveness probe (does not query external dependencies)."""
    return ok(get_liveness(settings))


@router.get("/ready", response_model=ApiResponse[ReadinessResponse])
def readiness_probe(
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[ReadinessResponse]:
    """Readiness probe verifying database connectivity and dependency config state."""
    report = get_readiness(db, settings)
    if report.status != "ready":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ok(report)


@router.get("/security", response_model=ApiResponse[dict[str, object]])
def security_health(
    settings: Settings = Depends(get_settings),
) -> ApiResponse[dict[str, object]]:
    """Non-sensitive security posture summary (never reveals secrets)."""
    limiter = get_rate_limiter()
    return ok(
        {
            "environment": settings.app_env,
            "password_hash_algorithm": "argon2id",
            "jwt_algorithm": settings.jwt_algorithm,
            "access_token_ttl_minutes": settings.jwt_access_token_expire_minutes,
            "refresh_token_ttl_days": settings.jwt_refresh_token_expire_days,
            "refresh_cookie_secure": settings.auth_cookie_secure,
            "refresh_cookie_samesite": settings.auth_cookie_samesite,
            "rate_limit_enabled": settings.rate_limit_enabled,
            "rate_limit_backend": limiter.backend_name,
            "rate_limit_distributed": limiter.distributed,
            "email_provider": settings.email_provider,
            "cors_wildcard_blocked": True,
            "connectors_sandbox_only": settings.connectors_require_sandbox_mode,
        }
    )
