"""Registry enforcing sandbox-only registration for Telegram + Synthetic connectors."""

from __future__ import annotations

from app.connectors.base import PlatformConnector
from app.connectors.synthetic import SyntheticTestConnector
from app.connectors.telegram import TelegramBotConnector
from app.core.config import Settings, get_settings


class ConnectorRegistry:
    """Centralized registry for authorized platform connectors."""

    def __init__(self) -> None:
        self._connectors: dict[str, PlatformConnector] = {}

    def register(self, connector: PlatformConnector) -> None:
        if not connector.sandbox_mode_only:
            raise ValueError(
                f"Refusing to register non-sandbox connector '{connector.connector_id}'."
            )
        self._connectors[connector.connector_id] = connector

    def get(self, connector_id: str) -> PlatformConnector | None:
        return self._connectors.get(connector_id)

    def list_connectors(self) -> list[PlatformConnector]:
        return list(self._connectors.values())


_registry_override: ConnectorRegistry | None = None
_default_registry: ConnectorRegistry | None = None


def set_connector_registry_override(registry: ConnectorRegistry | None) -> None:
    """Allow tests to inject a deterministic registry with mocked HTTP transports."""
    global _registry_override
    _registry_override = registry


def build_default_connector_registry(settings: Settings | None = None) -> ConnectorRegistry:
    cfg = settings or get_settings()
    reg = ConnectorRegistry()
    reg.register(SyntheticTestConnector())
    reg.register(
        TelegramBotConnector(
            bot_token=cfg.telegram_bot_token,
            webhook_secret=cfg.telegram_webhook_secret,
            allowed_chat_ids=cfg.telegram_allowed_chat_ids,
        )
    )
    return reg


def get_connector_registry() -> ConnectorRegistry:
    global _default_registry
    if _registry_override is not None:
        return _registry_override
    if _default_registry is None:
        _default_registry = build_default_connector_registry()
    return _default_registry
