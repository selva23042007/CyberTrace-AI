"""Agent 2: Information Extraction Agent.

Extracts structured indicators from authorized synthetic messages using strict
deterministic normalization, validation, and mandatory source-message linking.
The LLM is never the sole validation authority.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from app.agents.base import LLMProvider, execute_with_retry
from app.agents.guards.prompt_builder import build_safe_llm_request
from app.agents.orchestration.state import ExtractedIndicatorCandidate, ExtractionOutput
from app.models.enums import IndicatorClassification, IndicatorType

EXTRACTION_AGENT_VERSION = "1.0.0"

EXTRACTION_SYSTEM_PROMPT = (
    "You are the CyberTrace AI Information Extraction Agent.\n"
    "Extract only factual indicator references present inside the delimited untrusted messages.\n"
    "Every indicator must reference its exact source_message_id and verbatim source_excerpt.\n"
    "Never invent missing values. Classify each item as directly_observed, "
    "unverified_claim, or ai_inference."
)

# Deterministic extraction patterns for synthetic validation & test execution.
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_UPI_RE = re.compile(
    r"\b([a-zA-Z0-9._-]{2,64}@(?:upi|ybl|okaxis|okhdfcbank|okicici|oksbi|paytm|ibl|axl))\b",
    re.IGNORECASE,
)
_PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s-]?)?\d{10}(?!\w)")
_URL_RE = re.compile(r"https?://[^\s<>'\"]+", re.IGNORECASE)
_HANDLE_RE = re.compile(r"(?<!\S)@([A-Za-z0-9_]{3,32})\b")
_NAME_CLAIM_RE = re.compile(
    r"\b(?i:my name is|i am|call me)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\b"
)
_WALLET_RE = re.compile(r"\b(0x[a-fA-F0-9]{40})\b")
_LOCATION_CLAIM_RE = re.compile(
    r"\b(?i:based in|located in|from)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\b"
)


def normalize_indicator_value(indicator_type: IndicatorType, raw_value: str) -> str:
    """Apply deterministic normalization per indicator category."""
    cleaned = raw_value.strip()
    if indicator_type == IndicatorType.PHONE:
        digits = re.sub(r"\D", "", cleaned)
        return digits[-10:] if len(digits) > 10 else digits
    if indicator_type in {
        IndicatorType.EMAIL,
        IndicatorType.UPI_ID,
        IndicatorType.USERNAME,
        IndicatorType.DOMAIN,
    }:
        return cleaned.lower().lstrip("@")
    if indicator_type == IndicatorType.WEBSITE:
        parsed = urlparse(cleaned)
        host = parsed.netloc.lower()
        path = parsed.path.rstrip("/")
        return f"{parsed.scheme.lower() or 'https'}://{host}{path}"
    if indicator_type == IndicatorType.WALLET_ADDRESS:
        return cleaned.lower()
    return " ".join(cleaned.lower().split())


def _safe_excerpt(content: str, match_value: str, window: int = 80) -> str:
    idx = content.find(match_value)
    if idx < 0:
        return content[: min(len(content), 240)].strip()
    start = max(0, idx - window)
    end = min(len(content), idx + len(match_value) + window)
    return content[start:end].strip()


class InformationExtractionAgent:
    """Single-responsibility structured indicator extractor with provenance links."""

    agent_name = "information_extraction_agent"
    agent_version = EXTRACTION_AGENT_VERSION

    def __init__(self, provider: LLMProvider) -> None:
        self._provider = provider

    async def run(
        self,
        messages: list[dict[str, Any]],
        *,
        max_retries: int = 1,
        use_llm_enrichment: bool = True,
    ) -> tuple[ExtractionOutput, dict[str, Any], tuple[str, ...]]:
        valid_msg_ids = {str(m["message_id"]) for m in messages}
        external_inputs = [
            (f"msg:{m['message_id']}", str(m.get("content", ""))) for m in messages
        ]
        request, risk_flags = build_safe_llm_request(
            system_instruction=EXTRACTION_SYSTEM_PROMPT,
            task_instruction=(
                "Extract ONLY additional semantic indicators (aliases, payment references, "
                "associated accounts) not obvious from regex. Return ExtractionOutput JSON."
            ),
            external_inputs=external_inputs,
            purpose="indicator_extraction",
        )

        # Deterministic-first: extract structured indicators reliably without LLM latency.
        det_output = self.extract_deterministic(messages)
        merged: list[ExtractedIndicatorCandidate] = list(det_output.indicators)
        seen_keys: set[tuple[str, str, str]] = {
            (i.source_message_id, i.indicator_type.value, i.normalized_value) for i in merged
        }

        if self._provider.is_mock or not use_llm_enrichment:
            meta = {
                "agent": self.agent_name,
                "version": self.agent_version,
                "provider": (
                    self._provider.provider_name if self._provider.is_mock else "deterministic"
                ),
                "model": self._provider.model_name if self._provider.is_mock else None,
                "is_mock": self._provider.is_mock,
                "extraction_mode": (
                    "deterministic_mock" if self._provider.is_mock else "deterministic_only"
                ),
                "llm_status": "skipped",
                "attempts": 0,
                "deterministic_count": len(det_output.indicators),
                "extracted_count": len(merged),
            }
            return det_output, meta, risk_flags

        llm_added = 0
        skipped = 0
        llm_status = "succeeded"
        llm_error: str | None = None
        attempts = 0
        tokens_total = 0

        try:
            result = await execute_with_retry(
                self._provider,
                request,
                ExtractionOutput,
                max_retries=max_retries,
            )
            attempts = result.attempts
            tokens_total = result.usage.total_tokens
            for candidate in result.output.indicators:
                if candidate.source_message_id not in valid_msg_ids:
                    skipped += 1
                    continue
                normalized = normalize_indicator_value(
                    candidate.indicator_type, candidate.display_value
                )
                if not normalized:
                    skipped += 1
                    continue
                dedup_key = (
                    candidate.source_message_id,
                    candidate.indicator_type.value,
                    normalized,
                )
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)
                merged.append(
                    candidate.model_copy(
                        update={
                            "normalized_value": normalized,
                            "agent_version": self.agent_version,
                        }
                    )
                )
                llm_added += 1
            skipped += result.output.skipped_invalid_count
        except Exception as exc:
            # Honest safe fallback: preserve deterministic indicators & record LLM failure.
            llm_status = "failed"
            llm_error = type(exc).__name__

        output = ExtractionOutput(
            indicators=merged,
            skipped_invalid_count=skipped,
            agent_version=self.agent_version,
        )
        meta = {
            "agent": self.agent_name,
            "version": self.agent_version,
            "provider": self._provider.provider_name,
            "model": self._provider.model_name,
            "is_mock": self._provider.is_mock,
            "extraction_mode": (
                "deterministic_plus_llm" if llm_status == "succeeded" else "deterministic_fallback"
            ),
            "llm_status": llm_status,
            "llm_error": llm_error,
            "attempts": attempts,
            "tokens_total": tokens_total,
            "deterministic_count": len(det_output.indicators),
            "llm_added_count": llm_added,
            "extracted_count": len(merged),
            "skipped_invalid_count": output.skipped_invalid_count,
        }
        return output, meta, risk_flags

    @classmethod
    def extract_deterministic(cls, messages: list[dict[str, Any]]) -> ExtractionOutput:
        """Deterministic regex/normalizer extractor used in test mode and validation."""
        found: list[ExtractedIndicatorCandidate] = []
        seen_per_msg: set[tuple[str, str, str]] = set()

        def _add(
            *,
            msg_id: str,
            content: str,
            itype: IndicatorType,
            display: str,
            classification: IndicatorClassification,
            confidence: float,
            method: str,
        ) -> None:
            norm = normalize_indicator_value(itype, display)
            if not norm:
                return
            key = (msg_id, itype.value, norm)
            if key in seen_per_msg:
                return
            seen_per_msg.add(key)
            found.append(
                ExtractedIndicatorCandidate(
                    indicator_type=itype,
                    normalized_value=norm,
                    display_value=display.strip(),
                    classification=classification,
                    confidence_score=confidence,
                    source_message_id=msg_id,
                    source_excerpt=_safe_excerpt(content, display),
                    extraction_method=method,
                    agent_version=cls.agent_version,
                )
            )

        for msg in messages:
            msg_id = str(msg["message_id"])
            content = str(msg.get("content", ""))

            # UPI IDs first so we don't misclassify them as emails.
            upi_hits = set()
            for match in _UPI_RE.finditer(content):
                val = match.group(1)
                upi_hits.add(val.lower())
                _add(
                    msg_id=msg_id,
                    content=content,
                    itype=IndicatorType.UPI_ID,
                    display=val,
                    classification=IndicatorClassification.DIRECTLY_OBSERVED,
                    confidence=0.92,
                    method="deterministic_upi_regex",
                )

            for match in _EMAIL_RE.finditer(content):
                val = match.group(0)
                if val.lower() in upi_hits:
                    continue
                _add(
                    msg_id=msg_id,
                    content=content,
                    itype=IndicatorType.EMAIL,
                    display=val,
                    classification=IndicatorClassification.DIRECTLY_OBSERVED,
                    confidence=0.95,
                    method="deterministic_email_regex",
                )

            for match in _PHONE_RE.finditer(content):
                val = match.group(0)
                _add(
                    msg_id=msg_id,
                    content=content,
                    itype=IndicatorType.PHONE,
                    display=val,
                    classification=IndicatorClassification.DIRECTLY_OBSERVED,
                    confidence=0.88,
                    method="deterministic_phone_regex",
                )

            for match in _URL_RE.finditer(content):
                raw_url = match.group(0).rstrip(".,);")
                _add(
                    msg_id=msg_id,
                    content=content,
                    itype=IndicatorType.WEBSITE,
                    display=raw_url,
                    classification=IndicatorClassification.DIRECTLY_OBSERVED,
                    confidence=0.95,
                    method="deterministic_url_regex",
                )
                parsed = urlparse(raw_url)
                if parsed.netloc:
                    _add(
                        msg_id=msg_id,
                        content=content,
                        itype=IndicatorType.DOMAIN,
                        display=parsed.netloc,
                        classification=IndicatorClassification.DIRECTLY_OBSERVED,
                        confidence=0.95,
                        method="deterministic_domain_parse",
                    )

            for match in _WALLET_RE.finditer(content):
                _add(
                    msg_id=msg_id,
                    content=content,
                    itype=IndicatorType.WALLET_ADDRESS,
                    display=match.group(1),
                    classification=IndicatorClassification.DIRECTLY_OBSERVED,
                    confidence=0.93,
                    method="deterministic_wallet_regex",
                )

            for match in _HANDLE_RE.finditer(content):
                _add(
                    msg_id=msg_id,
                    content=content,
                    itype=IndicatorType.USERNAME,
                    display=f"@{match.group(1)}",
                    classification=IndicatorClassification.DIRECTLY_OBSERVED,
                    confidence=0.85,
                    method="deterministic_handle_regex",
                )

            for match in _NAME_CLAIM_RE.finditer(content):
                _add(
                    msg_id=msg_id,
                    content=content,
                    itype=IndicatorType.NAME,
                    display=match.group(1),
                    classification=IndicatorClassification.UNVERIFIED_CLAIM,
                    confidence=0.70,
                    method="deterministic_name_claim",
                )

            for match in _LOCATION_CLAIM_RE.finditer(content):
                _add(
                    msg_id=msg_id,
                    content=content,
                    itype=IndicatorType.CLAIMED_LOCATION,
                    display=match.group(1),
                    classification=IndicatorClassification.UNVERIFIED_CLAIM,
                    confidence=0.65,
                    method="deterministic_location_claim",
                )

        return ExtractionOutput(
            indicators=found,
            skipped_invalid_count=0,
            agent_version=cls.agent_version,
        )
