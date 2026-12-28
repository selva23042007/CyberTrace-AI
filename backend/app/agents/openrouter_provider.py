"""OpenRouter API adapter strictly enforcing NVIDIA Nemotron 3.5 Super VL (free variant).

Approved Model ID: nvidia/nemotron-3.5-super-vl:free
Official Endpoint: https://openrouter.ai/api/v1

Strict free-model policy:
- Never switches to a paid model automatically.
- Never enables paid fallbacks.
- Rejects any non-approved or non-free model ID before making a network call.
- Handles HTTP 429 (rate limited) and unavailable-model states honestly.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel

from app.agents.base import LLMRequest
from app.core.exceptions import AppError, ServiceUnavailableError

TModel = TypeVar("TModel", bound=BaseModel)

APPROVED_FREE_MODEL_ID = "nvidia/nemotron-3.5-super-vl:free"
DEFAULT_OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

OpenRouterTransport = Callable[
    [str, str, dict[str, Any] | None],
    Awaitable[tuple[int, dict[str, Any]]],
]


class OpenRouterLLMProvider:
    """Async OpenRouter chat-completions provider pinned to a single free model."""

    def __init__(
        self,
        *,
        api_key: str = "",
        base_url: str = DEFAULT_OPENROUTER_BASE_URL,
        model_name: str = APPROVED_FREE_MODEL_ID,
        timeout_seconds: float = 30.0,
        transport: OpenRouterTransport | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self._base_url = (base_url.strip() or DEFAULT_OPENROUTER_BASE_URL).rstrip("/")
        self._model_name = model_name.strip() or APPROVED_FREE_MODEL_ID
        self._timeout_seconds = timeout_seconds
        self._transport = transport
        self._last_status: str = (
            "configured" if self.is_configured else "not_configured"
        )
        self._last_checked_at: datetime | None = None
        self._last_error: str | None = None
        self._last_usage: dict[str, int] = {}

        self._enforce_free_model_policy()

    def _enforce_free_model_policy(self) -> None:
        if self._model_name != APPROVED_FREE_MODEL_ID or not self._model_name.endswith(":free"):
            raise AppError(
                f"Model '{self._model_name}' violates strict free-model policy. "
                f"Only '{APPROVED_FREE_MODEL_ID}' is approved.",
                code="PAID_MODEL_FORBIDDEN",
                status_code=403,
            )

    @property
    def provider_name(self) -> str:
        return "openrouter"

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key and self._model_name == APPROVED_FREE_MODEL_ID)

    @property
    def is_mock(self) -> bool:
        return False

    async def _request(
        self, method: str, path: str, payload: dict[str, Any] | None = None
    ) -> tuple[int, dict[str, Any]]:
        if self._transport is not None:
            return await self._transport(method, path, payload)
        url = f"{self._base_url}{path}"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://cybertrace-ai.local",
            "X-Title": "CyberTrace AI",
        }
        async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
            if method == "GET":
                resp = await client.get(url, headers=headers)
            else:
                resp = await client.post(url, headers=headers, json=payload or {})
            try:
                body = resp.json()
            except ValueError:
                body = {"error": {"message": f"Non-JSON response (HTTP {resp.status_code})."}}
            return resp.status_code, body

    async def verify_model_availability(self) -> dict[str, Any]:
        """Query OpenRouter /models to confirm the exact approved free model is present."""
        self._enforce_free_model_policy()
        try:
            code, data = await self._request("GET", "/models")
            self._last_checked_at = datetime.now(UTC)
            if code == 429:
                self._last_status = "rate_limited"
                self._last_error = "OpenRouter returned HTTP 429 (rate limited)."
                return self.health_check()
            if code >= 400:
                self._last_status = "error"
                self._last_error = f"OpenRouter /models returned HTTP {code}."
                return self.health_check()

            models = data.get("data", [])
            found = next((m for m in models if m.get("id") == APPROVED_FREE_MODEL_ID), None)
            if found is None:
                self._last_status = "model_unavailable"
                self._last_error = "AI STATUS: FREE MODEL UNAVAILABLE"
            else:
                pricing = found.get("pricing") or {}
                is_free = str(pricing.get("prompt", "1")) == "0" and str(
                    pricing.get("completion", "1")
                ) == "0"
                if not is_free:
                    self._last_status = "model_unavailable"
                    self._last_error = (
                        "AI STATUS: FREE MODEL UNAVAILABLE (model pricing is no longer zero)."
                    )
                else:
                    self._last_status = "connected" if self._api_key else "configured"
                    self._last_error = None
            return self.health_check()
        except Exception as exc:
            self._last_checked_at = datetime.now(UTC)
            self._last_status = "error"
            self._last_error = f"OpenRouter connectivity error ({type(exc).__name__})."
            return self.health_check()

    async def generate_structured(
        self,
        request: LLMRequest,
        response_schema: type[TModel],
    ) -> TModel:
        self._enforce_free_model_policy()
        if not self._api_key:
            self._last_status = "not_configured"
            raise ServiceUnavailableError(
                "OPENROUTER_API_KEY is not configured. Add it locally to backend/.env."
            )

        schema_hint = json.dumps(response_schema.model_json_schema())
        untrusted_section = "\n\n".join(request.untrusted_blocks)
        user_content = (
            f"{request.user_payload}\n\n"
            f"Respond ONLY with valid JSON matching this schema:\n{schema_hint}"
        )
        if untrusted_section:
            user_content = f"{user_content}\n\n{untrusted_section}"

        payload: dict[str, Any] = {
            "model": APPROVED_FREE_MODEL_ID,
            "temperature": request.temperature,
            "max_tokens": max(request.max_tokens, 1024),
            "reasoning": {"enabled": False},
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": request.system_instruction},
                {"role": "user", "content": user_content},
            ],
        }
        code, data = await self._request("POST", "/chat/completions", payload)
        self._last_checked_at = datetime.now(UTC)

        if code == 429:
            self._last_status = "rate_limited"
            self._last_error = "OpenRouter free-tier rate limit reached (HTTP 429)."
            raise ServiceUnavailableError(self._last_error)
        if code == 404:
            self._last_status = "model_unavailable"
            self._last_error = "AI STATUS: FREE MODEL UNAVAILABLE"
            raise ServiceUnavailableError(self._last_error)
        if code >= 400:
            self._last_status = "error"
            self._last_error = f"OpenRouter request failed (HTTP {code})."
            raise ServiceUnavailableError(self._last_error)

        choices = data.get("choices") or []
        msg_obj = (choices[0] if choices else {}).get("message") or {}
        raw_val = msg_obj.get("content")
        raw_content = raw_val.strip() if isinstance(raw_val, str) else ""
        if not raw_content:
            raise ServiceUnavailableError("OpenRouter returned an empty response.")

        usage = data.get("usage") or {}
        if isinstance(usage, dict):
            self._last_usage = {
                "prompt_tokens": int(usage.get("prompt_tokens", 0)),
                "completion_tokens": int(usage.get("completion_tokens", 0)),
                "total_tokens": int(usage.get("total_tokens", 0)),
            }

        self._last_status = "connected"
        self._last_error = None
        return response_schema.model_validate_json(raw_content)

    def health_check(self) -> dict[str, Any]:
        return {
            "provider": self.provider_name,
            "model": self._model_name,
            "base_url": self._base_url,
            "configured": self.is_configured,
            "is_mock": False,
            "free_only_enforced": True,
            "status": self._last_status,
            "last_checked_at": (
                self._last_checked_at.isoformat() if self._last_checked_at else None
            ),
            "last_error": self._last_error,
            "last_usage": self._last_usage,
        }
