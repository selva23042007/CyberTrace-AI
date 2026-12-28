"""Fully functional Synthetic Test Connector for local development and QA."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from app.connectors.base import ConnectorHealth, PlatformConnector
from app.connectors.schemas import (
    ConnectorState,
    ConnectorStatusInfo,
    NormalizedMessage,
    OutboundSendResult,
)


class SyntheticTestConnector(PlatformConnector):
    """Deterministic synthetic connector; clearly flags all events with test_data_flag=True."""

    connector_id = "synthetic"
    platform = "synthetic"
    display_name = "Synthetic Test Connector"
    version = "1.0.0"
    capabilities = ("inbound_events", "outbound_simulated", "delivery_events", "error_simulation")
    setup_requirements = "No external credentials required. Strictly synthetic test data."

    def __init__(self) -> None:
        super().__init__()
        self._state = ConnectorState.CONFIGURED
        self._is_live_verified = True

    def validate_configuration(self) -> tuple[bool, str]:
        return True, "Synthetic sandbox harness ready (test data only)."

    async def connect(self) -> ConnectorStatusInfo:
        self._state = ConnectorState.CONNECTED
        self._is_live_verified = True
        self._record_sync()
        return self.get_status(detail="Synthetic sandbox connected (not a live external platform).")

    def normalize_message(self, payload: dict[str, Any]) -> list[NormalizedMessage]:
        if payload.get("simulate_error"):
            self._record_error("Simulated connector normalization error.")
            raise ValueError("Simulated connector error.")

        ext_msg_id = str(payload.get("external_message_id") or f"syn-msg-{uuid.uuid4().hex[:12]}")
        ext_conv_id = str(payload.get("external_conversation_id") or "syn-conv-default")
        content = str(payload.get("content", "")).strip()
        ts_raw = payload.get("source_timestamp")
        source_ts = (
            datetime.fromisoformat(str(ts_raw).replace("Z", "+00:00"))
            if ts_raw
            else datetime.now(UTC)
        )
        if source_ts.tzinfo is None:
            source_ts = source_ts.replace(tzinfo=UTC)

        self._record_sync()
        return [
            NormalizedMessage(
                platform=self.platform,
                connector_id=self.connector_id,
                external_message_id=ext_msg_id,
                external_conversation_id=ext_conv_id,
                sender_reference=str(payload.get("sender_reference") or "synthetic-participant"),
                message_type=str(payload.get("message_type") or "text"),
                content=content,
                source_timestamp=source_ts.astimezone(UTC),
                event_metadata={"synthetic": True, "delivery_status": "received"},
                test_data_flag=True,
            )
        ]

    async def send_message(
        self,
        *,
        recipient: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> OutboundSendResult:
        if metadata and metadata.get("simulate_error"):
            self._record_error("Simulated outbound delivery failure.")
            return OutboundSendResult(
                success=False,
                detail="Simulated outbound failure.",
                simulated=True,
            )
        self._record_sync()
        return OutboundSendResult(
            success=True,
            external_message_id=f"syn-out-{uuid.uuid4().hex[:12]}",
            detail=f"Simulated delivery to synthetic recipient '{recipient}'.",
            simulated=True,
        )

    async def health_check(self) -> ConnectorHealth:
        return ConnectorHealth(
            connector_id=self.connector_id,
            configured=True,
            sandbox_mode=True,
            state=self._state,
            detail="Synthetic test connector operational (test data only).",
        )
