"""Provider-independent LLM integration contracts, retry handling, and test provider.

Real external SDK adapters (OpenAI, Anthropic, Google Gemini) plug into `LLMProvider`.
When no provider/key is configured, `UnconfiguredLLMProvider` fails closed without
silently falling back to mock AI. `DeterministicMockLLMProvider` is strictly for
automated testing and explicitly reports `is_mock=True`.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.core.exceptions import ServiceUnavailableError

logger = logging.getLogger("cybertrace.ai")

TModel = TypeVar("TModel", bound=BaseModel)


@dataclass(frozen=True)
class TokenUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass(frozen=True)
class LLMRequest:
    system_instruction: str
    user_payload: str
    untrusted_blocks: tuple[str, ...] = ()
    max_tokens: int = 1024
    temperature: float = 0.1
    timeout_seconds: int = 30
    purpose: str = "generic"


@dataclass(frozen=True)
class LLMResult[T: BaseModel]:
    output: T
    provider_name: str
    model_name: str
    is_mock: bool
    usage: TokenUsage = field(default_factory=TokenUsage)
    attempts: int = 1


class LLMProvider(Protocol):
    """Protocol implemented by OpenAI, Anthropic, Gemini, Ollama, or test adapters."""

    @property
    def provider_name(self) -> str: ...

    @property
    def model_name(self) -> str: ...

    @property
    def is_configured(self) -> bool: ...

    @property
    def is_mock(self) -> bool: ...

    async def generate_structured(
        self,
        request: LLMRequest,
        response_schema: type[TModel],
    ) -> TModel: ...

    def health_check(self) -> dict[str, Any]: ...


class UnconfiguredLLMProvider:
    """Honest fail-closed adapter used when no LLM provider is configured."""

    def __init__(self, provider_name: str = "none", model_name: str = "") -> None:
        self._provider_name = provider_name
        self._model_name = model_name

    @property
    def provider_name(self) -> str:
        return self._provider_name

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def is_configured(self) -> bool:
        return False

    @property
    def is_mock(self) -> bool:
        return False

    async def generate_structured(
        self,
        request: LLMRequest,
        response_schema: type[TModel],
    ) -> TModel:
        raise ServiceUnavailableError(
            "LLM provider is not configured. Set LLM_PROVIDER, LLM_MODEL, and credentials "
            "before invoking real AI agents."
        )

    def health_check(self) -> dict[str, Any]:
        return {
            "provider": self._provider_name,
            "model": self._model_name or None,
            "configured": False,
            "is_mock": False,
            "status": "unconfigured",
            "supported_future_adapters": ["openai", "gemini", "anthropic"],
        }


class DeterministicMockLLMProvider:
    """Explicit test-only deterministic provider (NEVER used silently in production)."""

    def __init__(
        self,
        *,
        responder: Callable[[LLMRequest, type[BaseModel]], BaseModel] | None = None,
        model_name: str = "deterministic-mock-v1",
    ) -> None:
        self._responder = responder
        self._model_name = model_name
        self.call_count = 0

    @property
    def provider_name(self) -> str:
        return "mock_deterministic"

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def is_configured(self) -> bool:
        return True

    @property
    def is_mock(self) -> bool:
        return True

    async def generate_structured(
        self,
        request: LLMRequest,
        response_schema: type[TModel],
    ) -> TModel:
        self.call_count += 1
        if self._responder is not None:
            raw = self._responder(request, response_schema)
            return response_schema.model_validate(raw)
        raise ServiceUnavailableError(
            "DeterministicMockLLMProvider received no handler for schema "
            f"'{response_schema.__name__}'."
        )

    def health_check(self) -> dict[str, Any]:
        return {
            "provider": self.provider_name,
            "model": self._model_name,
            "configured": True,
            "is_mock": True,
            "status": "mock_test_only",
            "supported_future_adapters": ["openai", "gemini", "anthropic"],
        }


async def execute_with_retry[T: BaseModel](
    provider: LLMProvider,
    request: LLMRequest,
    response_schema: type[T],
    *,
    max_retries: int = 2,
    timeout_seconds: float | None = None,
) -> LLMResult[T]:
    """Invoke provider with timeout, bounded retries, and Pydantic schema validation."""
    timeout = timeout_seconds if timeout_seconds is not None else float(request.timeout_seconds)
    last_error: Exception | None = None

    for attempt in range(1, max_retries + 2):
        try:
            raw = await asyncio.wait_for(
                provider.generate_structured(request, response_schema),
                timeout=timeout,
            )
            validated = response_schema.model_validate(raw)
            est_prompt = max(1, len(request.user_payload) // 4)
            est_completion = max(1, len(validated.model_dump_json()) // 4)
            logger.info(
                "LLM execution completed",
                extra={
                    "provider": provider.provider_name,
                    "is_mock": provider.is_mock,
                    "purpose": request.purpose,
                    "attempt": attempt,
                },
            )
            return LLMResult(
                output=validated,
                provider_name=provider.provider_name,
                model_name=provider.model_name,
                is_mock=provider.is_mock,
                usage=TokenUsage(
                    prompt_tokens=est_prompt,
                    completion_tokens=est_completion,
                    total_tokens=est_prompt + est_completion,
                ),
                attempts=attempt,
            )
        except ServiceUnavailableError:
            raise
        except Exception as exc:
            last_error = exc
            logger.warning(
                "LLM execution attempt failed",
                extra={
                    "provider": provider.provider_name,
                    "purpose": request.purpose,
                    "attempt": attempt,
                    "error_type": type(exc).__name__,
                },
            )
            if attempt > max_retries:
                break

    raise ServiceUnavailableError(
        f"LLM invocation failed after {max_retries + 1} attempts ({type(last_error).__name__})."
    ) from last_error


class ModelConfigService:
    """Centralized, secret-safe provider configuration inspection."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    def status_summary(self) -> dict[str, Any]:
        return {
            "provider": self._settings.llm_provider,
            "model": self._settings.openrouter_model or None,
            "is_configured": self._settings.is_llm_configured,
            "is_mock": False,
            "timeout_seconds": self._settings.llm_timeout_seconds,
            "max_tokens": self._settings.llm_max_tokens,
            "temperature": self._settings.llm_temperature,
            "supported_future_adapters": ["openrouter"],
            "note": (
                "OPENROUTER_API_KEY not configured; production workflows fail closed "
                "without silently falling back to paid or mock models."
                if not self._settings.is_llm_configured
                else "OpenRouter configured with approved free model only."
            ),
        }


def build_llm_provider(settings: Settings | None = None) -> LLMProvider:
    """Factory returning OpenRouterLLMProvider or failing closed."""
    cfg = settings or get_settings()
    if cfg.llm_provider == "openrouter" and cfg.openrouter_api_key:
        from app.agents.openrouter_provider import OpenRouterLLMProvider

        return OpenRouterLLMProvider(
            api_key=cfg.openrouter_api_key,
            base_url=cfg.openrouter_base_url,
            model_name=cfg.openrouter_model,
            timeout_seconds=float(cfg.llm_timeout_seconds),
        )
    return UnconfiguredLLMProvider(
        provider_name=cfg.llm_provider,
        model_name=cfg.openrouter_model,
    )
