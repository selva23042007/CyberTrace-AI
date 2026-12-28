# CyberTrace AI — Entity-Relationship Diagram

Complete Mermaid ER diagram for all **31 normalized PostgreSQL tables** (migration head `0002_enterprise_schema`).

```mermaid
erDiagram
    users ||--o{ user_roles : has
    roles ||--o{ user_roles : grants
    users ||--o{ user_roles : assigns
    roles ||--o{ role_permissions : includes
    permissions ||--o{ role_permissions : mapped_to

    users ||--o{ cases : creates
    users o|--o{ cases : assigned_to
    cases ||--o{ case_members : restricts_access
    users ||--o{ case_members : member
    cases ||--o{ case_notes : contains
    users ||--o{ case_notes : authors
    cases ||--o{ case_status_history : tracks

    platforms ||--o{ connected_accounts : hosts
    connected_accounts ||--o{ connector_events : emits

    cases ||--o{ conversations : groups
    connected_accounts ||--o{ conversations : conducts
    conversations ||--o{ messages : preserves
    conversations ||--o{ conversation_events : logs
    users o|--o{ conversation_events : triggers

    cases ||--o{ indicators : owns
    indicators ||--o{ indicator_sources : traced_to
    messages ||--o{ indicator_sources : supports
    indicators ||--o{ indicator_tags : labeled_with

    cases ||--o{ correlation_runs : runs
    cases ||--o{ relationships : scopes
    indicators ||--o{ relationships : source_same_case
    indicators ||--o{ relationships : target_same_case
    users o|--o{ relationships : reviews

    cases ||--o{ profiles : tracks_leads
    profiles ||--o{ profile_indicators : links
    indicators ||--o{ profile_indicators : supports_lead

    cases o|--o{ agent_runs : scopes
    conversations o|--o{ agent_runs : analyzes
    agent_runs ||--o{ ai_decisions : produces

    cases ||--o{ evidence : preserves
    messages o|--o{ evidence : referenced_by
    evidence ||--o{ evidence_verifications : verified_by

    cases ||--o{ approvals : governs
    conversations o|--o{ approvals : approval_for
    relationships o|--o{ approvals : review_for
    conversations ||--|| engagement_controls : bounded_by

    users o|--o{ audit_logs : actor
    cases o|--o{ audit_logs : audited_case
    cases ||--o{ reports : exports
    users ||--o{ notifications : receives
    cases o|--o{ notifications : notifies_about
```

> **Cross-Case Constraint Note:** `relationships.(source_indicator_id, case_id)` and `relationships.(target_indicator_id, case_id)` both reference `indicators.(id, case_id)` via composite foreign keys, enforcing intra-case isolation inside the database engine.
