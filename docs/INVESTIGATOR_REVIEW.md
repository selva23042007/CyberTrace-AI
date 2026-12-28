# Investigator Review Workflow

Correlation candidates and fraud patterns require explicit human-in-the-loop review before being relied upon as reviewed intelligence.

- **Relationships**: `POST /api/v1/intelligence/relationships/{relationship_id}/review` (requires `relationships.review` and case access). Supports `approved`, `rejected`, `requires_revision`, `pending`. Updates `relationships` and appends an immutable `approvals` record + `audit_logs` entry.
- **Fraud Patterns**: `POST /api/v1/intelligence/patterns/{pattern_id}/review` (requires `relationships.review` and case access). Persists review decisions in `approvals` (`approval_type = "fraud_pattern_review:<pattern_id>"`) without overwriting the original pattern candidate.
