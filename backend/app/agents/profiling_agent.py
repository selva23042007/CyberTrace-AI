"""Agent 4: Profiling and Reporting Agent.

Builds evidence-linked investigation lead summaries using cautious, non-accusatory
language ("observed", "claimed", "possible association", "requires verification",
"insufficient evidence"). Never labels a person or account as a criminal and
never treats unverified claims as confirmed identity.
"""

from __future__ import annotations

from typing import Any

from app.agents.orchestration.state import ProfileLeadOutput

PROFILING_AGENT_VERSION = "1.0.0"

_FRAUD_PATTERN_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("investment_fraud_indicators", ("guaranteed return", "crypto profit", "double money")),
    ("employment_fraud_indicators", ("registration fee", "job offer", "hiring deposit")),
    ("task_based_fraud_indicators", ("like and subscribe", "daily task", "prepaid task")),
    ("ecommerce_fraud_indicators", ("advance payment", "courier fee", "customs charge")),
    ("impersonation_indicators", ("bank official", "police", "kyc expired", "account blocked")),
    ("loan_financial_fraud_indicators", ("instant loan", "processing fee", "credit release")),
)


class ProfilingAndReportingAgent:
    """Generates cautious, evidence-linked investigation lead summaries."""

    agent_name = "profiling_and_reporting_agent"
    agent_version = PROFILING_AGENT_VERSION

    def generate_lead(
        self,
        *,
        case_id: str,
        run_id: str,
        messages: list[dict[str, Any]],
        conversation_context: dict[str, Any],
        indicators: list[dict[str, Any]],
        correlations: list[dict[str, Any]],
        evidence_references: list[str],
    ) -> tuple[ProfileLeadOutput, dict[str, Any]]:
        combined_text = " ".join(str(m.get("content", "")).lower() for m in messages)
        fraud_patterns = [
            label
            for label, keywords in _FRAUD_PATTERN_KEYWORDS
            if any(kw in combined_text for kw in keywords)
        ]

        unverified_claims = [
            i for i in indicators if i.get("classification") == "unverified_claim"
        ]
        contradicting_refs = [
            c.get("explanation", "")
            for c in correlations
            if c.get("match_type") == "contradictory"
        ]
        conv_ids = sorted(
            {str(m.get("conversation_id", "")) for m in messages if m.get("conversation_id")}
        )

        if not evidence_references and not indicators:
            confidence = 0.10
            summary_body = (
                "Insufficient evidence observed to form a meaningful association. "
                "Requires verification through authorized records."
            )
        else:
            base = 0.35 + min(0.35, 0.05 * len(indicators)) + (0.15 if evidence_references else 0.0)
            penalty = 0.15 if contradicting_refs else 0.0
            confidence = round(max(0.10, min(0.85, base - penalty)), 2)
            summary_body = (
                f"Observed {len(indicators)} indicator(s) across {len(conv_ids)} conversation(s) "
                f"({len(unverified_claims)} unverified claim(s), {len(contradicting_refs)} "
                f"contradiction(s), {len(evidence_references)} linked evidence record(s)). "
                "All associations are possible associations that require verification by an "
                "authorized investigator."
            )

        lead = ProfileLeadOutput(
            profile_reference=f"LEAD-{run_id[:8].upper()}",
            profile_type="investigation_lead",
            display_name=f"Investigation Lead ({run_id[:8].upper()})",
            summary=summary_body,
            associated_indicator_keys=[
                f"{i['indicator_type']}:{i['normalized_value']}" for i in indicators
            ],
            related_conversation_ids=conv_ids,
            observed_communication_patterns=(
                list(conversation_context.get("newly_observed_information", []))[:5]
            ),
            possible_fraud_patterns=fraud_patterns,
            supporting_evidence_refs=list(evidence_references),
            contradicting_evidence_refs=contradicting_refs,
            unresolved_questions=list(conversation_context.get("unresolved_questions", [])),
            confidence_assessment=confidence,
            verification_status="unverified",
            investigator_review_required=True,
            agent_version=self.agent_version,
        )
        meta = {
            "agent": self.agent_name,
            "version": self.agent_version,
            "provider": "deterministic_evidence_synthesizer",
            "is_mock": False,
            "fraud_patterns_flagged": len(fraud_patterns),
            "evidence_refs_count": len(evidence_references),
        }
        return lead, meta
