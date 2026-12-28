"""Agent 3: Intelligence Correlation Agent.

Compares extracted indicators within authorized case scope to surface:
- Exact / normalized exact matches
- Weak possible similarities (names, usernames, domains)
- Contradictions (conflicting claimed names)

Safeguards:
- A shared identifier NEVER proves shared identity.
- Exact matches and weak similarities remain distinct `MatchType` values.
- Never merges profiles or confirms identity.
- Every candidate relationship remains `pending_review` for investigator sign-off.
"""

from __future__ import annotations

from difflib import SequenceMatcher
from typing import Any

from app.agents.orchestration.state import CorrelationCandidate, CorrelationOutput
from app.models.enums import IndicatorType, MatchType

CORRELATION_AGENT_VERSION = "1.0.0"

_SIMILARITY_TYPES = {
    IndicatorType.NAME.value,
    IndicatorType.ALIAS.value,
    IndicatorType.USERNAME.value,
    IndicatorType.DOMAIN.value,
}


class IntelligenceCorrelationAgent:
    """Deterministic intra-case correlation engine with strict review safeguards."""

    agent_name = "intelligence_correlation_agent"
    agent_version = CORRELATION_AGENT_VERSION

    def correlate(
        self,
        indicators: list[dict[str, Any]],
    ) -> tuple[CorrelationOutput, dict[str, Any]]:
        candidates: list[CorrelationCandidate] = []
        exact_count = 0
        similarity_count = 0
        contradiction_count = 0

        # Group by indicator type using stable keys: "{type}:{norm}:{msg_id}"
        for i in range(len(indicators)):
            a = indicators[i]
            type_a = str(a["indicator_type"])
            norm_a = str(a["normalized_value"])
            key_a = f"{type_a}:{norm_a}:{a['source_message_id']}"
            for j in range(i + 1, len(indicators)):
                b = indicators[j]
                type_b = str(b["indicator_type"])
                if type_a != type_b:
                    continue
                norm_b = str(b["normalized_value"])
                key_b = f"{type_b}:{norm_b}:{b['source_message_id']}"
                if a["source_message_id"] == b["source_message_id"] and norm_a == norm_b:
                    continue

                if norm_a == norm_b:
                    match_type = (
                        MatchType.EXACT
                        if a["display_value"] == b["display_value"]
                        else MatchType.NORMALIZED_EXACT
                    )
                    exact_count += 1
                    candidates.append(
                        CorrelationCandidate(
                            source_indicator_key=key_a,
                            target_indicator_key=key_b,
                            relationship_type="shared_identifier",
                            match_type=match_type,
                            confidence_score=0.90 if match_type == MatchType.EXACT else 0.85,
                            explanation=(
                                f"Normalized {type_a} match observed across messages "
                                f"{a['source_message_id']} and {b['source_message_id']}. "
                                "A shared identifier does not establish shared identity."
                            ),
                            supporting_evidence=[
                                str(a["source_message_id"]),
                                str(b["source_message_id"]),
                            ],
                            contradicting_evidence=[],
                            review_status="pending_review",
                        )
                    )
                elif type_a == IndicatorType.NAME.value:
                    ratio = SequenceMatcher(None, norm_a, norm_b).ratio()
                    if 0.65 <= ratio < 1.0:
                        similarity_count += 1
                        candidates.append(
                            CorrelationCandidate(
                                source_indicator_key=key_a,
                                target_indicator_key=key_b,
                                relationship_type="possible_name_similarity",
                                match_type=MatchType.POSSIBLE_SIMILARITY,
                                confidence_score=round(ratio * 0.7, 2),
                                explanation=(
                                    f"Possible similarity between claimed names "
                                    f"'{a['display_value']}' and '{b['display_value']}'. "
                                    "Requires investigator verification."
                                ),
                                supporting_evidence=[
                                    str(a["source_message_id"]),
                                    str(b["source_message_id"]),
                                ],
                                review_status="pending_review",
                            )
                        )
                    else:
                        contradiction_count += 1
                        candidates.append(
                            CorrelationCandidate(
                                source_indicator_key=key_a,
                                target_indicator_key=key_b,
                                relationship_type="conflicting_claimed_name",
                                match_type=MatchType.CONTRADICTORY,
                                confidence_score=0.80,
                                explanation=(
                                    f"Contradictory claimed names observed: "
                                    f"'{a['display_value']}' vs '{b['display_value']}'. "
                                    "Preserved for investigator review."
                                ),
                                supporting_evidence=[
                                    str(a["source_message_id"]),
                                    str(b["source_message_id"]),
                                ],
                                contradicting_evidence=[
                                    f"{a['display_value']} != {b['display_value']}"
                                ],
                                review_status="pending_review",
                            )
                        )
                elif type_a in _SIMILARITY_TYPES:
                    ratio = SequenceMatcher(None, norm_a, norm_b).ratio()
                    if 0.70 <= ratio < 1.0:
                        similarity_count += 1
                        candidates.append(
                            CorrelationCandidate(
                                source_indicator_key=key_a,
                                target_indicator_key=key_b,
                                relationship_type=f"possible_{type_a}_similarity",
                                match_type=MatchType.POSSIBLE_SIMILARITY,
                                confidence_score=round(ratio * 0.65, 2),
                                explanation=(
                                    f"Possible similarity between {type_a} values "
                                    f"'{a['display_value']}' and '{b['display_value']}'. "
                                    "Weak similarity does not establish account ownership."
                                ),
                                supporting_evidence=[
                                    str(a["source_message_id"]),
                                    str(b["source_message_id"]),
                                ],
                                review_status="pending_review",
                            )
                        )

        output = CorrelationOutput(
            candidates=candidates,
            contradictions_detected=contradiction_count,
            exact_matches=exact_count,
            similarity_candidates=similarity_count,
            agent_version=self.agent_version,
        )
        meta = {
            "agent": self.agent_name,
            "version": self.agent_version,
            "provider": "deterministic_rule_engine",
            "is_mock": False,
            "exact_matches": exact_count,
            "similarity_candidates": similarity_count,
            "contradictions_detected": contradiction_count,
        }
        return output, meta
