# CyberTrace AI — Architecture

## 1. Architectural Style

CyberTrace AI follows a **layered, modular monolith** with clean separation of concerns so components can later be extracted into independent services without premature distributed-systems overhead.

### Backend Layers (`backend/app/`)

| Layer | Directory | Responsibility |
| --- | --- | --- |
| API / Transport | `api/` | FastAPI routers, request validation, response envelopes, DI, RBAC guards |
| Core | `core/` | Pydantic Settings, structured JSON logging, exceptions, constants, response helpers |
| Security | `security/` | Argon2id hashing, JWT signing/verification, RBAC matrix, SHA-256 hashing, untrusted-data framing |
| Services | `services/` | Business workflows, transaction boundaries, audit recording |
| Repositories | `repositories/` | SQLAlchemy 2.x query encapsulation (zero raw SQL string interpolation) |
| Models | `models/` | Relational ORM schema (`UUID` PKs, foreign keys, composite indexes) |
| Schemas | `schemas/` | Typed Pydantic v2 DTOs decoupled from ORM models |
| Database | `database/` | Engine lifecycle, declarative base/mixins, transactional session dependency |
| AI Agents | `agents/` | Provider-independent `LLMProvider` protocol, safe prompt builder, LangGraph state contracts |
| Connectors | `connectors/` | Sandbox-only `PlatformConnector` ABC and registry |

### Frontend Layers (`frontend/src/`)

| Layer | Directory | Responsibility |
| --- | --- | --- |
| App | `app/` | `QueryClientProvider`, `AuthProvider`, route definitions |
| Components | `components/` | Reusable layout (`AppShell`), UI primitives (`SurfaceCard`, `StatusBadge`), feedback (`ErrorBanner`) |
| Features | `features/` | Feature-scoped auth context/route guard and TanStack Query hooks |
| Pages | `pages/` | Route-level views (`OverviewPage`, `LoginPage`, `DashboardPage`, `ModulesPage`, `AuditPage`) |
| Lib | `lib/` | Typed `apiRequest` envelope client and public Vite env loader |
| Types | `types/` | Shared TypeScript interfaces mirroring backend API contracts |

## 2. Database Schema (Foundation Revision `0001_initial_foundation`)

Managed exclusively through Alembic migrations (`backend/migrations/`). Automatic `Base.metadata.create_all()` is never used by the running application.

- `roles`: `id (UUID PK)`, `name (unique, indexed)`, `description`, `is_system`, `created_at`, `updated_at`
- `users`: `id (UUID PK)`, `email (unique, indexed)`, `full_name`, `password_hash (Argon2id)`, `is_active`, `is_verified`, `last_login_at`, `created_at`, `updated_at`
- `user_roles`: composite PK `(user_id FK -> users.id ON DELETE CASCADE, role_id FK -> roles.id ON DELETE RESTRICT)`, `assigned_at`
- `audit_logs`: `id (UUID PK)`, `actor_user_id (FK -> users.id ON DELETE SET NULL)`, `actor_email`, `action`, `outcome`, `resource_type`, `resource_id`, `request_id`, `ip_address`, `user_agent`, `description`, `metadata_json (JSONB on PostgreSQL)`, `created_at` with composite indexes on `(action, created_at)`, `(actor_user_id, created_at)`, and `(resource_type, resource_id)`

## 3. API Envelope Contract

All REST endpoints under `/api/v1` return structured envelopes:

- **Success:** `{ "success": true, "data": ..., "message": ..., "meta": { "request_id": "..." } }`
- **Error:** `{ "success": false, "error": { "code": "...", "message": "...", "details": ... }, "meta": { "request_id": "..." } }`

Every response echoes `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, and `Cache-Control: no-store`.

## 4. AI Orchestration & External Connectors

- `LLMProvider` (`backend/app/agents/base.py`) decouples workflow logic from any specific model vendor (`openai`, `anthropic`, `gemini`, `ollama`, `custom`).
- When `LLM_PROVIDER=none` or credentials are absent, `build_llm_provider()` returns `UnconfiguredLLMProvider`, which fails closed with HTTP `503` instead of fabricating outputs.
- `build_safe_llm_request()` wraps all external inputs in unguessable `<<<UNTRUSTED_DATA_*>>>` envelopes with a mandatory data-isolation system policy and returns heuristic risk flags for audit logging.
- `PlatformConnector` (`backend/app/connectors/base.py`) enforces `sandbox_mode_only = True` at instantiation and registration time.

## 5. 15-Module Readiness Matrix

Exact live status is also exposed by `GET /api/v1/system/modules`:

- **Foundation (Task 01):** M01 Authentication & RBAC, M02 Investigator Dashboard shell, M09 Evidence Integrity primitives (SHA-256), M13 Audit Logging, M14 System Administration baseline, M15 Monitoring & Operational Health.
- **Interface Only:** M04 Authorized Platform Connectors, M05 Conversation Management Agent (contracts & prompt guards).
- **Planned:** M03 Case Management, M06 Information Extraction Agent, M07 Intelligence Correlation Agent, M08 Profiling & Reporting Agent, M10 Investigator Approval & Review, M11 Intelligence Relationship Graph, M12 PDF/CSV/Excel Reporting.
