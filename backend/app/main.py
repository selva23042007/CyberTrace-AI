"""FastAPI application factory for CyberTrace AI."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.constants import HEADER_REQUEST_ID
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, request_id_var

logger = logging.getLogger("cybertrace.app")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    logger.info(
        "CyberTrace AI backend starting",
        extra={
            "extra_fields": {
                "version": settings.app_version,
                "environment": settings.app_env,
                "llm_provider": settings.llm_provider,
                "connectors_enabled": settings.connectors_enabled,
            }
        },
    )
    yield
    logger.info("CyberTrace AI backend shutting down")


def create_app(settings_override: Settings | None = None) -> FastAPI:
    settings = settings_override or get_settings()
    configure_logging(level=settings.log_level, log_format=settings.log_format)

    expose_docs = settings.app_env != "production"
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Production-oriented investigation-support platform for authorized, "
            "synthetic-environment cybercrime research."
        ),
        docs_url="/docs" if expose_docs else None,
        redoc_url="/redoc" if expose_docs else None,
        openapi_url="/openapi.json" if expose_docs else None,
        lifespan=lifespan,
    )

    # Strict CORS allowlist (wildcards rejected in Settings)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            HEADER_REQUEST_ID,
            settings.csrf_header_name,
        ],
        expose_headers=[HEADER_REQUEST_ID],
    )

    # Host header protection
    if settings.trusted_hosts_list:
        app.add_middleware(
            TrustedHostMiddleware,
            allowed_hosts=settings.trusted_hosts_list,
        )

    @app.middleware("http")
    async def request_context_and_security_headers(
        request: Request,
        call_next,  # type: ignore[no-untyped-def]
    ) -> Response:
        content_length = request.headers.get("content-length")
        if content_length and content_length.isdigit():
            body_limit = (
                settings.evidence_max_file_size_bytes + 1_048_576
                if request.url.path.endswith("/evidence")
                else settings.max_request_body_bytes
            )
            if int(content_length) > body_limit:
                from fastapi.responses import JSONResponse

                return JSONResponse(
                    status_code=413,
                    content={
                        "success": False,
                        "error": {
                            "code": "PAYLOAD_TOO_LARGE",
                            "message": "Request body exceeds configured size limit.",
                        },
                        "meta": {"request_id": request_id_var.get()},
                    },
                )

        incoming_id = request.headers.get(HEADER_REQUEST_ID, "").strip()
        req_id = incoming_id[:64] if incoming_id else str(uuid.uuid4())
        token = request_id_var.set(req_id)
        started = time.perf_counter()
        try:
            response: Response = await call_next(request)
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            request_id_var.reset(token)

        response.headers[HEADER_REQUEST_ID] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cache-Control"] = "no-store"
        if request.url.path not in {"/docs", "/redoc"}:
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; frame-ancestors 'none'"
            )
        if settings.app_env in {"staging", "production"}:
            response.headers["Strict-Transport-Security"] = (
                "max-age=63072000; includeSubDomains; preload"
            )

        logger.info(
            "HTTP request completed",
            extra={
                "extra_fields": {
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                }
            },
        )
        return response

    register_exception_handlers(app)

    @app.get("/health", tags=["Health"])
    def root_health() -> dict[str, str]:
        return {"status": "ok", "service": settings.app_name, "version": settings.app_version}

    @app.get("/ready", tags=["Health"])
    def root_ready() -> Response:
        from fastapi.responses import JSONResponse
        from sqlalchemy import text

        from app.database.session import get_session_factory
        from app.services.storage import get_evidence_storage
        from app.websites.playwright_service import PlaywrightBrowserService

        db_ok = False
        migration_rev: str | None = None
        try:
            with get_session_factory()() as db:
                db_ok = db.execute(text("SELECT 1")).scalar() == 1
                if db_ok:
                    migration_rev = db.execute(
                        text("SELECT version_num FROM alembic_version LIMIT 1")
                    ).scalar()
        except Exception as exc:
            logger.error(
                "Readiness database check failed",
                extra={"extra_fields": {"error_type": type(exc).__name__}},
            )
            db_ok = False

        storage = get_evidence_storage(settings)
        pw_health = PlaywrightBrowserService().health()
        status_code = 200 if db_ok else 503
        return JSONResponse(
            status_code=status_code,
            content={
                "status": "ready" if db_ok else "unavailable",
                "database": "connected" if db_ok else "unavailable",
                "migration_revision": migration_rev,
                "evidence_storage_backend": storage.backend_name,
                "browser_automation": pw_health["status"],
            },
        )

    # Primary versioned prefix (/api/v1) plus unversioned alias (/api) for Task 03 route parity.
    app.include_router(api_v1_router, prefix=settings.api_v1_prefix)
    if settings.api_v1_prefix != "/api":
        app.include_router(api_v1_router, prefix="/api", include_in_schema=False)
    return app


app = create_app()
