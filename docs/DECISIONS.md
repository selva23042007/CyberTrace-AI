# Architecture Decision Records (ADRs)

## ADR-001: Treat Opened Workspace Root as Repository Root
- **Status:** Accepted
- **Context:** The task template illustrates a `CyberTrace-AI/` folder. The active workspace directory (`honeypot/`) was empty.
- **Decision:** Place `frontend/`, `backend/`, `infrastructure/`, `docs/`, `scripts/`, `test-data/`, `.gitignore`, `docker-compose.yml`, and `README.md` directly at the workspace root rather than nesting an extra `CyberTrace-AI/` folder.
- **Consequences:** Clean IDE integration, simpler Docker build contexts, and standard monorepo layout.

## ADR-002: Modular Monolith Over Microservices for v0.1
- **Status:** Accepted
- **Context:** Premature microservices add operational cost, distributed transaction complexity, and auth propagation overhead before domain boundaries stabilize.
- **Decision:** Build a strongly layered modular monolith (`api -> services -> repositories -> models`, plus isolated `agents/` and `connectors/` boundaries) backed by a single PostgreSQL 16 database.
- **Consequences:** Simpler local dev and atomic transactions now; clear seams for extracting AI workers or connectors later.

## ADR-003: SQLAlchemy 2.x with `psycopg` v3 and Explicit Alembic Migrations
- **Status:** Accepted
- **Context:** Production PostgreSQL schemas require reproducible, reviewed migrations rather than automatic `create_all()`.
- **Decision:** Use SQLAlchemy 2.x typed ORM mappings, `psycopg[binary]` v3, native `Uuid(as_uuid=True)`, PostgreSQL `JSONB` (via `.with_variant()` for SQLite test portability), and Alembic `upgrade head` executed by a dedicated migration step.
- **Consequences:** Safe schema evolution and fast isolated unit/API tests without hiding production PostgreSQL semantics.

## ADR-004: Argon2id + Short-Lived JWT + In-Memory Frontend Access Token
- **Status:** Accepted
- **Context:** Password storage and token handling must resist offline cracking and XSS exfiltration.
- **Decision:** Use Argon2id (`argon2-cffi`) with OWASP-aligned parameters, 15-minute JWT access tokens, 7-day refresh tokens with strict claim validation, and keep frontend access tokens strictly in React memory (never `localStorage`).
- **Consequences:** Eliminates persistent token theft via `localStorage`. Tradeoff: refreshing the browser tab requires signing in again until Phase 1 hardening adds `HttpOnly; Secure; SameSite=Strict` refresh cookies with server-side rotation/revocation.

## ADR-005: Fail-Closed AI Provider & Sandbox-Only Connector Contracts
- **Status:** Accepted
- **Context:** External LLM APIs and platform integrations require explicit credentials, approvals, and strict ethical boundaries.
- **Decision:** Default `LLM_PROVIDER=none` and return HTTP `503` via `UnconfiguredLLMProvider` instead of fabricating outputs. Require `sandbox_mode_only=True` in `PlatformConnector` and `ConnectorRegistry`.
- **Consequences:** Zero accidental outbound API calls, zero fake integrations presented as functional, and hard programmatic guardrails against non-sandbox connectors.

## ADR-006: Docker Python 3.12 Slim + Local Compatibility Range `>=3.12,<3.15`
- **Status:** Accepted
- **Context:** The local workstation provides Python 3.14.6 via `uv`, while Python 3.12 Slim has the broadest mature wheel ecosystem for Docker images (especially when adding future ML/PDF libraries).
- **Decision:** Pin container builds to `python:3.12-slim` while keeping backend dependencies compatible with `>=3.12,<3.15`.
- **Consequences:** Reproducible production images and smooth local execution on modern workstations.

## ADR-007: Tailwind CSS v4 + TanStack Query v5 + React Router v7
- **Status:** Accepted
- **Context:** Modern React 19 + Vite 6 stacks benefit from zero-config Tailwind v4 CSS plugin, standardized server-state caching, and strict TypeScript typing.
- **Decision:** Standardize frontend on React 19, TypeScript strict mode, Vite 6, Tailwind CSS v4 (`@tailwindcss/vite`), React Router v7, TanStack Query v5, and Vitest + Testing Library.
- **Consequences:** Fast builds, minimal boilerplate, clean separation between server state (TanStack Query) and auth/UI state.
