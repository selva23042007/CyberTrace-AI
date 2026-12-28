"""Structured JSON logging with request-ID correlation and basic secret redaction."""

from __future__ import annotations

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

REDACTED_KEYS: frozenset[str] = frozenset(
    {
        "password",
        "password_hash",
        "authorization",
        "authorization_header",
        "token",
        "access_token",
        "refresh_token",
        "jwt_secret_key",
        "api_key",
        "llm_api_key",
        "openrouter_api_key",
        "telegram_bot_token",
        "telegram_webhook_secret",
        "bot_token",
        "webhook_secret",
        "x-telegram-bot-api-secret-token",
        "database_url",
        "chat_id",
        "secret",
    }
)


def _redact_mapping(data: dict[str, Any]) -> dict[str, Any]:
    sanitized: dict[str, Any] = {}
    for key, value in data.items():
        if key.lower() in REDACTED_KEYS:
            sanitized[key] = "[REDACTED]"
        elif isinstance(value, dict):
            sanitized[key] = _redact_mapping(value)
        else:
            sanitized[key] = value
    return sanitized


class JsonLogFormatter(logging.Formatter):
    """Formats log records as single-line structured JSON."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_var.get(),
        }
        extra_fields = getattr(record, "extra_fields", None)
        if isinstance(extra_fields, dict):
            payload["context"] = _redact_mapping(extra_fields)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO", log_format: str = "json") -> None:
    """Configure root logger for the backend process."""
    root = logging.getLogger()
    root.setLevel(level.upper())

    # Replace existing handlers cleanly on re-configuration.
    root.handlers.clear()
    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level.upper())

    if log_format == "json":
        handler.setFormatter(JsonLogFormatter())
    else:
        handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
        )
    root.addHandler(handler)

    # Keep verbose third-party loggers reasonable.
    logging.getLogger("uvicorn.access").setLevel(logging.INFO)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
