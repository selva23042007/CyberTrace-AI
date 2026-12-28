# CyberTrace AI — Enterprise Database Architecture

## 1. Design Principles

- **Database Engine:** PostgreSQL 16 (production/development) with SQLAlchemy 2.x ORM and Alembic migrations as the sole authoritative schema source.
- **Keys & Timestamps:** UUIDv4 primary keys (`Uuid(as_uuid=True)`) and timezone-aware UTC timestamps (`TIMESTAMPTZ` / `DateTime(timezone=True)`).
- **Normalization First:** Core investigation records are fully normalized relational tables. `JSONB` (6 columns total) is restricted strictly to genuinely flexible payloads (`connector_events.event_payload`, `messages.source_metadata`, `correlation_runs.result_summary`, `agent_runs.output_data`, `engagement_controls.approved_scope`, `audit_logs.metadata_json`).
- **Cross-Case Isolation:** `relationships` enforces composite foreign keys `(source_indicator_id, case_id)` and `(target_indicator_id, case_id)` referencing `indicators(id, case_id)`, guaranteeing at the **RDBMS level** that a relationship cannot link indicators across unrelated cases. Self-loops are blocked via `CHECK (source_indicator_id <> target_indicator_id)`.
- **Evidence & Message Preservation:** `ON DELETE RESTRICT` prevents cascading deletion of `cases`, `conversations`, `messages`, `indicators`, `evidence`, `evidence_verifications`, `agent_runs`, `ai_decisions`, `reports`, and `audit_logs`. Historical user actor references use `ON DELETE SET NULL` to preserve provenance when accounts are removed.
- **Backward Compatibility with Task 01:** `0002_enterprise_schema` extends Task 01's `user_roles` (adding `assigned_by`) and `audit_logs` (adding `case_id`, retaining `actor_user_id` and `metadata_json`, and exposing ORM synonyms `actor_id` / `details`). Existing roles (`admin`, `lead_investigator`, `investigator`, `analyst`, `auditor`, `viewer`) are preserved while adding `senior_investigator` and `reviewer`.

## 2. Complete 31-Table Catalog

### A. User & Access Management (5 tables)
| Table | PK | Key Columns & Constraints | Purpose |
| --- | --- | --- | --- |
| `users` | `id (UUID)` | `email (UQ, IX)`, `password_hash (Argon2id)`, `is_active`, `is_verified`, `last_login_at` | Platform operator accounts |
| `roles` | `id (UUID)` | `name (UQ, IX)`, `description`, `is_system` | Named RBAC roles |
| `permissions` | `id (UUID)` | `permission_key (UQ, IX)`, `description` | Granular permission catalog |
| `user_roles` | `(user_id, role_id)` | `assigned_by FK -> users(id) SET NULL`, `assigned_at` | User-to-role assignments with provenance |
| `role_permissions` | `(role_id, permission_id)` | FKs `CASCADE` | Role-to-permission mappings |

### B. Investigation & Case Management (4 tables)
| Table | PK | Key Columns & Constraints | Purpose |
| --- | --- | --- | --- |
| `cases` | `id (UUID)` | `case_reference (UQ)`, `priority (CHECK)`, `status (CHECK)`, `created_by (RESTRICT)`, `assigned_to (SET NULL)` | Authorized investigation cases |
| `case_members` | `id (UUID)` | `UQ(case_id, user_id)`, `access_level (CHECK)` | Case-level access isolation grants |
| `case_notes` | `id (UUID)` | `case_id (RESTRICT)`, `author_id (RESTRICT)`, `IX(case_id, created_at)` | Investigator notes |
| `case_status_history` | `id (UUID)` | `case_id (RESTRICT)`, `new_status (CHECK)`, `changed_by (SET NULL)` | Immutable case lifecycle trail |

### C. Platform & Connector Management (3 tables)
| Table | PK | Key Columns & Constraints | Purpose |
| --- | --- | --- | --- |
| `platforms` | `id (UUID)` | `platform_name (UQ)`, `platform_type`, `integration_method`, `is_enabled` | Registered sandbox platforms (zero secrets) |
| `connected_accounts` | `id (UUID)` | `UQ(platform_id, external_account_id)`, `connection_status (CHECK)` | Authorized sandbox accounts |
| `connector_events` | `id (UUID)` | `UQ(connected_account_id, external_event_id)`, `event_payload (JSONB)`, `processing_status (CHECK)` | Raw connector event envelopes |

### D. Conversation Management (3 tables)
| Table | PK | Key Columns & Constraints | Purpose |
| --- | --- | --- | --- |
| `conversations` | `id (UUID)` | `UQ(connected_account_id, external_conversation_id)`, `UQ(id, case_id)`, `conversation_status (CHECK)` | Controlled conversation threads |
| `messages` | `id (UUID)` | `UQ(conversation_id, external_message_id)`, `sender_type (CHECK)`, `source_metadata (JSONB)` | Preserved original messages (never overwritten by AI) |
| `conversation_events` | `id (UUID)` | `conversation_id (RESTRICT)`, `actor_id (SET NULL)` | Conversation control/lifecycle events |

### E. Intelligence Extraction (3 tables)
| Table | PK | Key Columns & Constraints | Purpose |
| --- | --- | --- | --- |
| `indicators` | `id (UUID)` | `UQ(id, case_id)`, `indicator_type (CHECK)`, `classification (CHECK)`, `confidence_score (0..1)`, `verification_status (CHECK)` | Extracted structured indicators |
| `indicator_sources` | `id (UUID)` | `UQ(indicator_id, message_id)`, `source_excerpt`, `extraction_method` | Mandatory traceability to source messages |
| `indicator_tags` | `id (UUID)` | `UQ(indicator_id, tag)`, `IX(tag)` | Flexible indicator tagging |

### F. Intelligence Correlation (2 tables)
| Table | PK | Key Columns & Constraints | Purpose |
| --- | --- | --- | --- |
| `relationships` | `id (UUID)` | Composite FKs `(source_indicator_id, case_id)` & `(target_indicator_id, case_id)`, `no_self_loop CHECK`, `match_type (CHECK)`, `review_status (CHECK)`, `confidence_score (0..1)` | Intra-case indicator links (shared ID alone ≠ same person) |
| `correlation_runs` | `id (UUID)` | `case_id (RESTRICT)`, `execution_status (CHECK)`, `result_summary (JSONB)` | Correlation execution audit |

### G. Suspect / Account Profiles (2 tables)
| Table | PK | Key Columns & Constraints | Purpose |
| --- | --- | --- | --- |
| `profiles` | `id (UUID)` | `case_id (RESTRICT)`, `verification_status (CHECK)`, `confidence_score (0..1)` | Investigation lead profiles (not confirmed identities) |
| `profile_indicators` | `(profile_id, indicator_id)` | `association_status (CHECK)`, `linked_by (SET NULL)` | Profile-to-indicator supporting links |

### H. AI Agent Management (2 tables)
| Table | PK | Key Columns & Constraints | Purpose |
| --- | --- | --- | --- |
| `agent_runs` | `id (UUID)` | `execution_status (CHECK)`, `output_data (JSONB)` (no raw prompts/secrets) | Agent execution history |
| `ai_decisions` | `id (UUID)` | `agent_run_id (RESTRICT)`, `confidence_score (0..1)`, `requires_review`, `review_status (CHECK)` | Explainable AI decisions |

### I. Evidence Management (2 tables)
| Table | PK | Key Columns & Constraints | Purpose |
| --- | --- | --- | --- |
| `evidence` | `id (UUID)` | `case_id (RESTRICT)`, `message_id (RESTRICT)`, `file_size >= 0`, `length(sha256_hash) = 64`, `integrity_status (CHECK)` | Evidence artifact metadata & SHA-256 hash |
| `evidence_verifications` | `id (UUID)` | `evidence_id (RESTRICT)`, `expected_hash/calculated_hash len=64`, `verification_result (CHECK)` | Historical integrity verification records |

### J. Approval & Investigator Control (2 tables)
| Table | PK | Key Columns & Constraints | Purpose |
| --- | --- | --- | --- |
| `approvals` | `id (UUID)` | `case_id (RESTRICT)`, `approval_status (CHECK)`, `requested_by/reviewed_by (SET NULL)` | Mandatory human-in-the-loop review records |
| `engagement_controls` | `id (UUID)` | `conversation_id (UQ, RESTRICT)`, `control_status (CHECK)`, `approved_scope (JSONB)` | Per-conversation authorization & kill-switch |

### K. Audit & Reporting (3 tables)
| Table | PK | Key Columns & Constraints | Purpose |
| --- | --- | --- | --- |
| `audit_logs` | `id (UUID)` | `actor_user_id (SET NULL)`, `case_id (RESTRICT)`, `metadata_json (JSONB)`, composite indexes on `(action, created_at)`, `(actor_user_id, created_at)`, `(case_id, created_at)` | Append-only accountability trail |
| `reports` | `id (UUID)` | `case_id (RESTRICT)`, `report_status (CHECK)`, `sha256_hash (NULL or len=64)` | Generated export metadata & digest |
| `notifications` | `id (UUID)` | `user_id (CASCADE)`, `case_id (SET NULL)`, `IX(user_id, is_read, created_at)` | Operator alerts & review notifications |

## 3. Data Retention & Growth Assumptions

- **Original evidence, messages, status history, and audit logs:** Retained under organizational legal/policy hold; never cascade-deleted. Use `status='archived'` for closed cases/conversations.
- **Growth hotspots:** `messages`, `connector_events`, `audit_logs`, and `agent_runs` are indexed on their parent FK and timestamp columns (`(conversation_id, sent_at)`, `(connected_account_id, received_at)`, `(case_id, created_at)`). Time-based PostgreSQL partitioning is intentionally deferred until measured volume warrants it.
