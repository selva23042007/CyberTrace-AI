"""Provider-independent email service (never logs password-reset tokens)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol

from app.core.config import Settings

logger = logging.getLogger("cybertrace.email")


@dataclass(frozen=True)
class CapturedResetEmail:
    recipient: str
    reset_token: str
    expires_minutes: int


class EmailProvider(Protocol):
    @property
    def provider_name(self) -> str: ...

    @property
    def is_configured(self) -> bool: ...

    def send_password_reset(
        self,
        *,
        recipient: str,
        reset_token: str,
        expires_minutes: int,
    ) -> None: ...


class UnconfiguredEmailProvider:
    """Safe default when no SMTP/API email provider is configured."""

    provider_name = "none"
    is_configured = False

    def send_password_reset(
        self,
        *,
        recipient: str,
        reset_token: str,
        expires_minutes: int,
    ) -> None:
        # Never log raw reset tokens or sensitive links.
        logger.warning(
            "Password reset email skipped because EMAIL_PROVIDER is not configured.",
            extra={"extra_fields": {"expires_minutes": expires_minutes}},
        )


class DevelopmentCaptureEmailProvider:
    """In-memory capture strictly for development and automated tests.

    Blocked by Settings validation in staging and production environments.
    Never logs the raw token.
    """

    provider_name = "dev_capture"
    is_configured = True

    def __init__(self) -> None:
        self.sent_messages: list[CapturedResetEmail] = []

    def send_password_reset(
        self,
        *,
        recipient: str,
        reset_token: str,
        expires_minutes: int,
    ) -> None:
        self.sent_messages.append(
            CapturedResetEmail(
                recipient=recipient,
                reset_token=reset_token,
                expires_minutes=expires_minutes,
            )
        )

    def clear(self) -> None:
        self.sent_messages.clear()


_dev_capture_provider = DevelopmentCaptureEmailProvider()


def get_dev_capture_email_provider() -> DevelopmentCaptureEmailProvider:
    return _dev_capture_provider


def build_email_provider(settings: Settings) -> EmailProvider:
    if settings.email_provider == "dev_capture":
        if settings.app_env in {"staging", "production"}:
            raise RuntimeError("dev_capture email provider is forbidden in staging/production.")
        return _dev_capture_provider
    return UnconfiguredEmailProvider()
