# Intelligence Correlation Rules

The Intelligence Correlation Agent (`backend/app/agents/correlation_agent.py`) compares normalized indicators within authorized case scope.

## Match Categories

| `match_type` | Condition | Safeguard |
| --- | --- | --- |
| `exact` | Identical type, normalized value, and display value across distinct messages | Does **not** prove shared identity |
| `normalized_exact` | Identical type and normalized value, differing raw formatting | Does **not** prove shared identity |
| `possible_similarity` | Fuzzy `SequenceMatcher` similarity above threshold (names `>= 0.65`, handles/domains/aliases `>= 0.70`) | Weak similarity only; never auto-merged |
| `contradictory` | Conflicting claimed names | Preserved explicitly alongside supporting evidence |

## Human Approval Requirement

Every candidate relationship is persisted with `review_status = "pending_review"`. Only an authorized reviewer holding `relationships.review` and case access may transition it via `POST /api/v1/ai/relationships/{relationship_id}/review` (`approved`, `rejected`, `requires_revision`, `pending`).
