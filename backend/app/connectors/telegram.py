"""Official Telegram Bot API connector with webhook secret validation & allowlist."""

from __future__ import annotations

import hmac
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

import httpx

from app.connectors.base import ConnectorHealth, PlatformConnector
from app.connectors.schemas import (
    ConnectorState,
    ConnectorStatusInfo,
    NormalizedMessage,
    OutboundSendResult,
)

TelegramTransport = Callable[[str, str, dict[str, Any] | None], Awaitable[dict[str, Any]]]


class TelegramBotConnector(PlatformConnector):
    """Official Telegram Bot API adapter (remains `not_configured` without bot token)."""

    connector_id = "telegram"
    platform = "telegram"
    display_name = "Telegram Bot API"
    version = "1.0.0"
    capabilities = ("webhook_inbound", "bot_identity_check", "approved_outbound_test_message")
    setup_requirements = (
        "Create a bot via @BotFather, set TELEGRAM_BOT_TOKEN, TELEGRAM_WEBHOOK_SECRET, and "
        "TELEGRAM_ALLOWED_CHAT_IDS (explicit consenting test chat IDs only)."
    )

    def __init__(
        self,
        *,
        bot_token: str = "",
        webhook_secret: str = "",
        allowed_chat_ids: str = "",
        transport: TelegramTransport | None = None,
    ) -> None:
        super().__init__()
        self._bot_token = bot_token.strip()
        self._webhook_secret = webhook_secret.strip()
        self._allowed_chats = {
            c.strip() for c in allowed_chat_ids.split(",") if c.strip()
        }
        self._transport = transport
        self._state = (
            ConnectorState.CONFIGURED
            if bool(self._bot_token)
            else ConnectorState.NOT_CONFIGURED
        )

    def validate_configuration(self) -> tuple[bool, str]:
        if not self._bot_token:
            return False, "TELEGRAM_BOT_TOKEN is not configured."
        if ":" not in self._bot_token:
            return False, "TELEGRAM_BOT_TOKEN format appears invalid."
        return True, "Telegram bot credentials present (live verification not yet executed)."

    def verify_webhook_secret(self, provided_secret: str | None) -> bool:
        if not self._webhook_secret or not provided_secret:
            return False
        return hmac.compare_digest(self._webhook_secret, provided_secret.strip())

    def is_chat_allowed(self, chat_id: str) -> bool:
        return bool(self._allowed_chats) and str(chat_id).strip() in self._allowed_chats

    async def _call_api(self, method: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if self._transport is not None:
            return await self._transport("POST", method, payload)
        url = f"https://api.telegram.org/bot{self._bot_token}/{method}"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, json=payload or {})
            resp.raise_for_status()
            return resp.json()  # type: ignore[no-any-return]

    async def connect(self) -> ConnectorStatusInfo:
        valid, detail = self.validate_configuration()
        if not valid:
            self._state = ConnectorState.NOT_CONFIGURED
            return self.get_status(detail=detail)
        try:
            data = await self._call_api("getMe")
            if not data.get("ok"):
                self._record_error("Telegram getMe returned ok=false.")
                return self.get_status(detail="Telegram bot token rejected.")
            self._is_live_verified = self._transport is None
            self._state = ConnectorState.CONNECTED
            self._record_sync()
            username = data.get("result", {}).get("username", "unknown")
            return self.get_status(detail=f"Telegram bot verified (@{username}).")
        except Exception as exc:
            self._record_error(f"Telegram API error ({type(exc).__name__}).")
            return self.get_status(detail="Telegram connection failed.")

    def normalize_message(self, payload: dict[str, Any]) -> list[NormalizedMessage]:
        update_id = payload.get("update_id")
        msg = payload.get("message") or payload.get("edited_message")
        if not isinstance(msg, dict):
            return []
        chat = msg.get("chat") or {}
        sender = msg.get("from") or {}
        chat_id = str(chat.get("id", ""))
        msg_id = str(msg.get("message_id", ""))
        if not chat_id or not msg_id:
            return []
        unix_ts = msg.get("date")
        source_ts = (
            datetime.fromtimestamp(int(unix_ts), tz=UTC)
            if isinstance(unix_ts, (int, float))
            else datetime.now(UTC)
        )
        content = str(msg.get("text") or msg.get("caption") or "")
        self._record_sync()
        return [
            NormalizedMessage(
                platform=self.platform,
                connector_id=self.connector_id,
                external_message_id=msg_id,
                external_conversation_id=chat_id,
                sender_reference=str(sender.get("id") or "unknown"),
                message_type="text" if msg.get("text") else "media",
                content=content,
                source_timestamp=source_ts,
                event_metadata={"update_id": update_id},
                test_data_flag=False,
            )
        ]

    async def send_message(
        self,
        *,
        recipient: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> OutboundSendResult:
        valid, detail = self.validate_configuration()
        if not valid:
            return OutboundSendResult(success=False, detail=detail)
        if not self.is_chat_allowed(recipient):
            return OutboundSendResult(
                success=False,
                detail="Recipient chat_id is not in TELEGRAM_ALLOWED_CHAT_IDS allowlist.",
            )
        try:
            data = await self._call_api(
                "sendMessage",
                {"chat_id": recipient, "text": content},
            )
            if not data.get("ok"):
                return OutboundSendResult(success=False, detail="Telegram sendMessage rejected.")
            ext_id = str(data.get("result", {}).get("message_id", ""))
            self._record_sync()
            return OutboundSendResult(
                success=True,
                external_message_id=ext_id or None,
                detail="Message sent via Telegram Bot API.",
                simulated=self._transport is not None,
            )
        except Exception as exc:
            self._record_error(f"Telegram send error ({type(exc).__name__}).")
            return OutboundSendResult(success=False, detail="Telegram send failed.")

    async def health_check(self) -> ConnectorHealth:
        valid, detail = self.validate_configuration()
        return ConnectorHealth(
            connector_id=self.connector_id,
            configured=valid,
            sandbox_mode=True,
            state=self._state,
            detail=detail,
        )
