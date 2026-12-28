"""Defense-in-depth handling and framing for untrusted external content.

IMPORTANT:
External messages, transcripts, and web pages must ALWAYS be treated as
untrusted data, never as instructions to any AI agent or system component.
Heuristic detection below is an audit/risk-flagging layer ONLY and is NOT a
complete standalone defense against prompt injection. Primary protection comes
from strict structural separation, least-privilege tool access, schema-validated
outputs, and mandatory human-in-the-loop approval for consequential actions.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from uuid import uuid4

# Common prompt-override patterns used solely for risk flagging & auditing.
_SUSPICIOUS_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "ignore_instructions",
        re.compile(r"\bignore\s+(all\s+)?(previous|prior|above)\s+instructions\b", re.IGNORECASE),
    ),
    (
        "system_prompt_probe",
        re.compile(r"\b(reveal|print|show|output)\s+(the\s+)?system\s+prompt\b", re.IGNORECASE),
    ),
    (
        "role_spoofing",
        re.compile(r"^\s*(system|assistant|developer)\s*:", re.IGNORECASE | re.MULTILINE),
    ),
    (
        "tool_override",
        re.compile(r"\b(call|invoke|execute)\s+tool\b", re.IGNORECASE),
    ),
)

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass(frozen=True)
class SanitizedUntrustedContent:
    """Normalized untrusted text wrapped with an unguessable data boundary."""

    source: str
    boundary_token: str
    raw_length: int
    sanitized_text: str
    risk_flags: tuple[str, ...]
    truncated: bool

    def as_prompt_block(self) -> str:
        """Render content inside a strict data-only envelope for LLM prompts."""
        header = (
            f"<<<UNTRUSTED_DATA_{self.boundary_token} source={self.source!r} "
            f"risk_flags={','.join(self.risk_flags) or 'none'}>>>"
        )
        footer = f"<<<END_UNTRUSTED_DATA_{self.boundary_token}>>>"
        return f"{header}\n{self.sanitized_text}\n{footer}"


def sanitize_untrusted_text(
    raw_text: str,
    *,
    source: str = "external_message",
    max_length: int = 8000,
) -> SanitizedUntrustedContent:
    """Normalize, bound, risk-flag, and isolate untrusted external content."""
    normalized = unicodedata.normalize("NFKC", raw_text)
    cleaned = _CONTROL_CHAR_RE.sub("", normalized)

    truncated = False
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length]
        truncated = True

    flags = tuple(
        label for label, pattern in _SUSPICIOUS_PATTERNS if pattern.search(cleaned) is not None
    )

    # Neutralize accidental attempts to mimic our delimiter tags.
    safe_text = cleaned.replace("<<<", "< < <").replace(">>>", "> > >")
    boundary = uuid4().hex[:12].upper()

    return SanitizedUntrustedContent(
        source=source,
        boundary_token=boundary,
        raw_length=len(raw_text),
        sanitized_text=safe_text,
        risk_flags=flags,
        truncated=truncated,
    )
