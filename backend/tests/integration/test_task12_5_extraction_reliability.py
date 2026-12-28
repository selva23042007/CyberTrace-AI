"""Prompt 12.5 tests: deterministic-first extraction & honest OpenRouter fallback."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.agents.extraction_agent import InformationExtractionAgent
from app.agents.openrouter_provider import APPROVED_FREE_MODEL_ID, OpenRouterLLMProvider
from app.core.exceptions import AppError
from app.models.enums import IndicatorType

SAMPLE_MSG_ID = str(uuid.uuid4())
SAMPLE_MESSAGES = [
    {
        "message_id": SAMPLE_MSG_ID,
        "content": (
            "Contact @test_seller_01 via demo@example.org or +91 9876543210. "
            "Pay demo.pay@ybl at https://example.org/demo."
        ),
    }
]


@pytest.mark.anyio
async def test_deterministic_only_skips_llm_request() -> None:
    calls = 0

    async def should_not_be_called(method: str, path: str, payload: dict[str, Any] | None):
        nonlocal calls
        calls += 1
        return 200, {}

    provider = OpenRouterLLMProvider(api_key="sk-or-test", transport=should_not_be_called)
    agent = InformationExtractionAgent(provider)
    output, meta, _ = await agent.run(SAMPLE_MESSAGES, use_llm_enrichment=False)

    assert calls == 0
    assert meta["extraction_mode"] == "deterministic_only"
    assert meta["llm_status"] == "skipped"
    found_types = {i.indicator_type for i in output.indicators}
    assert {
        IndicatorType.USERNAME,
        IndicatorType.EMAIL,
        IndicatorType.PHONE,
        IndicatorType.UPI_ID,
        IndicatorType.WEBSITE,
        IndicatorType.DOMAIN,
    }.issubset(found_types)
    assert all(i.source_message_id == SAMPLE_MSG_ID for i in output.indicators)


@pytest.mark.anyio
async def test_null_malformed_and_timeout_llm_fall_back_honestly() -> None:
    # 1. Null message.content from reasoning model.
    async def null_transport(method: str, path: str, payload: dict[str, Any] | None):
        assert payload is not None
        assert payload.get("reasoning") == {"enabled": False}
        assert payload["model"] == APPROVED_FREE_MODEL_ID
        return 200, {"choices": [{"message": {"content": None}}]}

    agent_null = InformationExtractionAgent(
        OpenRouterLLMProvider(api_key="sk-or-test", transport=null_transport)
    )
    out_null, meta_null, _ = await agent_null.run(SAMPLE_MESSAGES, max_retries=0)
    assert meta_null["extraction_mode"] == "deterministic_fallback"
    assert meta_null["llm_status"] == "failed"
    assert len(out_null.indicators) >= 5

    # 2. Malformed JSON response.
    async def bad_json_transport(method: str, path: str, payload: dict[str, Any] | None):
        return 200, {"choices": [{"message": {"content": "{not valid json"}}]}

    agent_bad = InformationExtractionAgent(
        OpenRouterLLMProvider(api_key="sk-or-test", transport=bad_json_transport)
    )
    out_bad, meta_bad, _ = await agent_bad.run(SAMPLE_MESSAGES, max_retries=0)
    assert meta_bad["extraction_mode"] == "deterministic_fallback"
    assert meta_bad["llm_status"] == "failed"
    assert len(out_bad.indicators) >= 5

    # 3. Timeout failure.
    async def timeout_transport(method: str, path: str, payload: dict[str, Any] | None):
        raise TimeoutError("simulated timeout")

    agent_to = InformationExtractionAgent(
        OpenRouterLLMProvider(api_key="sk-or-test", transport=timeout_transport)
    )
    out_to, meta_to, _ = await agent_to.run(SAMPLE_MESSAGES, max_retries=1)
    assert meta_to["extraction_mode"] == "deterministic_fallback"
    assert meta_to["llm_status"] == "failed"
    assert len(out_to.indicators) >= 5
    assert all(i.source_message_id == SAMPLE_MSG_ID for i in out_to.indicators)


def test_no_paid_model_fallback() -> None:
    with pytest.raises(AppError) as exc_info:
        OpenRouterLLMProvider(api_key="sk-or-test", model_name="openai/gpt-4o")
    assert exc_info.value.code == "PAID_MODEL_FORBIDDEN"
