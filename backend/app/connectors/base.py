"""Abstract contract for authorized, sandbox-compliant platform connectors.

Compliance constraint:
Connectors MUST operate exclusively inside authorized, consenting test
environments using synthetic accounts/data. Unauthorized access, credential
or OTP collection, CAPTCHA bypass, and platform-restriction bypass are strictly
prohibited.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.connectors.schemas import (
    ConnectorState,
    ConnectorStatusInfo,
    NormalizedMessage,
    OutboundSendResult,
)


@dataclass(frozen=True)
class ConnectorHealth:
    connector_id: str
    configured: bool
    sandbox_mode: bool
    detail: str
    state: ConnectorState = ConnectorState.NOT_CONFIGURED


class PlatformConnector(ABC):
    """Base contract for official platform integrations and synthetic harnesses."""

    connector_id: str
    platform: str = "generic"
    display_name: str
    version: str = "1.0.0"
    sandbox_mode_only: bool = True
    capabilities: tuple[str, ...] = ()
    setup_requirements: str = ""

    def __init__(self) -> None:
        if not self.sandbox_mode_only:
            raise ValueError(
                f"Connector '{getattr(self, 'connector_id', 'unknown')}' must enforce "
                "sandbox_mode_only=True."
            )
        self._state: ConnectorState = ConnectorState.NOT_CONFIGURED
        self._last_sync_at: datetime | None = None
        self._last_error_at: datetime | None = None
        self._last_error_detail: str | None = None
        self._is_live_verified: bool = False

    async def initialize(self) -> None:
        """Prepare connector runtime state without exposing credentials."""
        valid, _ = self.validate_configuration()
        self._state = ConnectorState.CONFIGURED if valid else ConnectorState.NOT_CONFIGURED

    def validate_configuration(self) -> tuple[bool, str]:
        return False, "Configuration validation not implemented."

    async def connect(self) -> ConnectorStatusInfo:
        valid, detail = self.validate_configuration()
        if not valid:
            self._state = ConnectorState.NOT_CONFIGURED
            return self.get_status(detail=detail)
        self._state = ConnectorState.AWAITING_AUTHORIZATION
        return self.get_status(detail="Configuration present; awaiting live verification.")

    async def disconnect(self) -> ConnectorStatusInfo:
        self._is_live_verified = False
        valid, _ = self.validate_configuration()
        self._state = ConnectorState.DISCONNECTED if valid else ConnectorState.NOT_CONFIGURED
        return self.get_status(detail="Connector disconnected.")

    def get_status(self, *, detail: str | None = None) -> ConnectorStatusInfo:
        valid, cfg_detail = self.validate_configuration()
        return ConnectorStatusInfo(
            connector_id=self.connector_id,
            platform=self.platform,
            display_name=self.display_name,
            version=self.version,
            state=self._state,
            configured=valid,
            sandbox_mode=self.sandbox_mode_only,
            is_live_verified=self._is_live_verified,
            capabilities=list(self.capabilities),
            last_sync_at=self._last_sync_at,
            last_error_at=self._last_error_at,
            last_error_detail=self._last_error_detail,
            detail=detail if detail is not None else cfg_detail,
            setup_requirements=self.setup_requirements,
        )

    def _record_sync(self) -> None:
        self._last_sync_at = datetime.now(UTC)

    def _record_error(self, safe_detail: str) -> None:
        self._last_error_at = datetime.now(UTC)
        self._last_error_detail = safe_detail
        self._state = ConnectorState.ERROR

    async def receive_event(self, payload: dict[str, Any]) -> list[NormalizedMessage]:
        return self.normalize_message(payload)

    def normalize_message(self, payload: dict[str, Any]) -> list[NormalizedMessage]:
        return []

    async def send_message(
        self,
        *,
        recipient: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> OutboundSendResult:
        return OutboundSendResult(
            success=False,
            detail=f"Outbound messaging not available for connector '{self.connector_id}'.",
        )

    @abstractmethod
    async def health_check(self) -> ConnectorHealth:
        """Report honest configuration/connectivity status without faking success."""


class PlannedPlatformConnector(PlatformConnector):
    """Explicit placeholder for future officially supported platform integrations."""

    def __init__(
        self,
        *,
        connector_id: str,
        platform: str,
        display_name: str,
        setup_requirements: str,
    ) -> None:
        self.connector_id = connector_id
        self.platform = platform
        self.display_name = display_name
        self.capabilities = ()
        self.setup_requirements = setup_requirements
        super().__init__()
        self._state = ConnectorState.NOT_CREATED

    def validate_configuration(self) -> tuple[bool, str]:
        return False, f"{self.display_name} connector is not yet created."

    async def health_check(self) -> ConnectorHealth:
        return ConnectorHealth(
            connector_id=self.connector_id,
            configured=False,
            sandbox_mode=True,
            state=ConnectorState.NOT_CREATED,
            detail=f"{self.display_name} integration is planned (not created).",
        )
