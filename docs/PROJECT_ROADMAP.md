# CyberTrace AI — Product Roadmap

## Phase 1: Foundation & Security Baseline *(Current — Task 01)*

- [x] Repository structure, Docker Compose, PostgreSQL 16 config, AWS blueprint
- [x] FastAPI layered architecture, Pydantic Settings, structured JSON logging, exception handlers
- [x] SQLAlchemy 2.x models & Alembic initial migration (`roles`, `users`, `user_roles`, `audit_logs`)
- [x] Argon2id hashing, JWT access/refresh tokens, RBAC permission matrix
- [x] SHA-256 evidence integrity primitives & untrusted-content isolation wrappers
- [x] Provider-independent LLM protocol & sandbox-only connector contract
- [x] React/TS/Vite/Tailwind/Router/TanStack Query frontend foundation
- [x] Initial unit & API integration tests
- [ ] Hardening: refresh-token rotation/revocation store, `HttpOnly` cookie auth, login rate limiting, MFA, CI workflow, live PostgreSQL migration verification

## Phase 2: Case Management & Evidence Vault

- Case CRUD, lifecycle state machine (`draft` -> `authorized` -> `active` -> `review` -> `closed`), assignments, and authorization scope records
- Evidence ingestion pipeline computing SHA-256 digests on upload, WORM-ready storage abstraction (local dev / S3 Object Lock prod), and chain-of-custody verification endpoints
- Audit log hash chaining and append-only database triggers
- Investigator Dashboard real case/evidence metrics

## Phase 3: Authorized Platform Connectors (Sandbox Only)

- Implement first concrete synthetic sandbox connector (simulated local messaging simulator)
- Connector health checks, structured message ingestion, and strict rate/scope enforcement
- Untrusted content quarantine and risk-flag audit alerts

## Phase 4: Agentic AI Orchestration & Human-in-the-Loop Review

- Concrete provider adapters (`openai`, `anthropic`, `gemini`, `ollama`) behind `LLMProvider`
- LangGraph workflows for:
  - Conversation Management Agent (drafts only; mandatory investigator approval gate)
  - Information Extraction Agent (strict structured schema extraction from isolated transcripts)
- Investigator Approval & Review queue UI with approve/edit/reject audit logging

## Phase 5: Intelligence Correlation, Graph & Profiling

- Intelligence Correlation Agent linking synthetic indicators across authorized cases
- Interactive Intelligence Relationship Graph UI backed by graph query API
- Profiling & Reporting Agent producing evidence-cited drafts with mandatory human sign-off

## Phase 6: Reporting, Observability & Production Deployment

- PDF, CSV, and Excel exports with embedded SHA-256 integrity manifests
- OpenTelemetry tracing, Prometheus metrics, alerting dashboards
- Terraform/CDK AWS IaC deployment (VPC, ECS Fargate, RDS PostgreSQL Multi-AZ, S3 Object Lock, Secrets Manager, WAF)
- Load testing, penetration testing, and operational runbooks
