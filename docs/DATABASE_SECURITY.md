# Database Security & Privacy Controls

## 1. Least-Privilege Database Access

- Application runtime uses a dedicated non-superuser role (`cybertrace_app`) scoped strictly to the `cybertrace` database with zero `SUPERUSER`, `CREATEDB`, or `CREATEROLE` privileges.
- In production (RDS PostgreSQL), separate:
  - `cybertrace_migrator` (DDL privileges, used exclusively by the CI/CD migration task)
  - `cybertrace_app` (DML only; `SELECT`/`INSERT`/`UPDATE` — no `DROP`/`ALTER`/`TRUNCATE`)
  - `cybertrace_readonly` (optional auditor/BI replica access)

## 2. Secrets & Connection Security

- Connection URIs (`DATABASE_URL`) are loaded exclusively from environment variables / AWS Secrets Manager — never hardcoded or committed.
- Raw platform API keys, tokens, OTPs, and session cookies are **never** stored in `platforms`, `connected_accounts`, `connector_events`, or `agent_runs`.
- Production deployments require TLS connections (`sslmode=verify-full`) and RDS KMS encryption at rest.
- Local Docker Compose binds PostgreSQL exclusively to `127.0.0.1:5432`.

## 3. Data Minimization & Synthetic-Only Testing

- Only investigation-relevant structured indicators are stored in `indicators`, every row requiring traceability via `indicator_sources`.
- `agent_runs` stores sanitized output references/summaries — never unrestricted raw prompts or credentials.
- All development and automated test fixtures MUST contain 100% synthetic data.

## 4. Authorization, Isolation & Immutability

- **Case-Level Isolation:** `case_members` models explicit per-case access grants; `CaseRepository.list_accessible_for_user()` filters strictly by creator or membership.
- **Cross-Case Link Prevention:** Enforced at *both* the service layer (`IntelligenceService`) and the database layer (composite FKs on `relationships`).
- **Role Escalation Prevention:** Public registration is disabled; privileged roles (`admin`, `senior_investigator`, `reviewer`) can only be granted via `users:write` admin operations or env-driven bootstrap seeding.
- **Evidence & Message Integrity:** `ON DELETE RESTRICT` blocks cascading deletion of `messages`, `evidence`, `evidence_verifications`, `reports`, and `audit_logs`.
- **SHA-256 Scope Disclaimer:** A SHA-256 digest detects post-storage modification of an artifact, but does **not** by itself guarantee authenticity, origin, or tamper-proof custody. Pair hashes with WORM storage (S3 Object Lock), access logging, and operational chain-of-custody procedures.

## 5. Safe Logging & Error Handling

- Raw SQLAlchemy/psycopg exceptions are caught inside services, rolled back cleanly, and mapped to sanitized domain errors (`ConflictError`, `NotFoundError`, `AppError`).
- Structured logs redact sensitive keys and must not log full `message_content` or `event_payload` bodies.

## 6. Retention & Controlled Archival

- Original evidence, messages, status history, and audit records are retained per authorized policy rather than hard-deleted.
- Closed cases/conversations transition to `status='archived'`.
- Automated future hardening: PostgreSQL row-level security (RLS) policies, append-only triggers + hash chaining on `audit_logs`, and pgAudit shipping to CloudWatch/SIEM.
