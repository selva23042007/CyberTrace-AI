"""Unit tests for fail-closed LLM provider and sandbox-only connector registry."""

from __future__ import annotations

import asyncio

import pytest
from pydantic import BaseModel

from app.agents.base import LLMRequest, UnconfiguredLLMProvider, build_llm_provider
from app.connectors.base import ConnectorHealth, PlatformConnector
from app.connectors.registry import ConnectorRegistry
from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError


class _DummyOutput(BaseModel):
    summary: str


class _SandboxConnector(PlatformConnector):
    connector_id = "synthetic_echo"
    display_name = "Synthetic Echo"
    sandbox_mode_only = True

    async def health_check(self) -> ConnectorHealth:
        return ConnectorHealth(
            connector_id=self.connector_id,
            configured=False,
            sandbox_mode=True,
            detail="Synthetic test connector",
        )


class _UnsafeConnector(PlatformConnector):
    connector_id = "unsafe_live"
    display_name = "Unsafe Live"
    sandbox_mode_only = False

    async def health_check(self) -> ConnectorHealth:
        return ConnectorHealth("unsafe_live", False, False, "invalid")


def test_unconfigured_llm_provider_fails_closed() -> None:
    unconfigured_settings = Settings(
        jwt_secret_key="x" * 48,
        llm_provider="none",
        openrouter_api_key="",
    )
    provider = build_llm_provider(unconfigured_settings)
    assert isinstance(provider, UnconfiguredLLMProvider)
    assert provider.is_configured is False

    with pytest.raises(ServiceUnavailableError):
        asyncio.run(
            provider.generate_structured(
                LLMRequest(system_instruction="sys", user_payload="user"),
                _DummyOutput,
            )
        )


def test_connector_registry_enforces_sandbox_only() -> None:
    registry = ConnectorRegistry()
    sandbox = _SandboxConnector()
    registry.register(sandbox)
    assert registry.get("synthetic_echo") is sandbox

    with pytest.raises(ValueError, match="sandbox_mode_only=True"):
        _UnsafeConnector()
