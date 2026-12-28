"""Operational health and dependency readiness checks."""

from __future__ import annotations

import logging

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.connectors.registry import ConnectorRegistry
from app.core.config import Settings
from app.database.session import check_database_connection
from app.schemas.health import DependencyCheck, LivenessResponse, ReadinessResponse

logger = logging.getLogger("cybertrace.health")


def get_liveness(settings: Settings) -> LivenessResponse:
    return LivenessResponse(
        status="alive",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
    )


def get_readiness(db: Session, settings: Settings) -> ReadinessResponse:
    checks: dict[str, DependencyCheck] = {}
    degraded = False

    try:
        db_ok = check_database_connection(db)
        checks["database"] = DependencyCheck(
            status="ok" if db_ok else "error",
            detail="PostgreSQL connectivity verified." if db_ok else "Unexpected query result.",
        )
        if not db_ok:
            degraded = True
    except SQLAlchemyError as exc:
        logger.warning("Database readiness probe failed: %s", exc.__class__.__name__)
        checks["database"] = DependencyCheck(
            status="error",
            detail="Database connection failed.",
        )
        degraded = True

    if settings.is_llm_configured:
        checks["llm_provider"] = DependencyCheck(
            status="ok",
            detail=f"Provider '{settings.llm_provider}' configured (live probe deferred).",
        )
    else:
        checks["llm_provider"] = DependencyCheck(
            status="unconfigured",
            detail="LLM_PROVIDER is set to 'none' or credentials are not supplied.",
        )

    registry = ConnectorRegistry()
    registered = registry.list_connectors()
    checks["platform_connectors"] = DependencyCheck(
        status="ok" if (settings.connectors_enabled and registered) else "unconfigured",
        detail=(
            f"{len(registered)} sandbox connector(s) registered."
            if registered
            else "No authorized sandbox connectors registered in Task 01 foundation."
        ),
    )

    return ReadinessResponse(
        status="degraded" if degraded else "ready",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        checks=checks,
    )
