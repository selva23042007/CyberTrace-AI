# Security Testing Guide

## Test Suites

- `backend/tests/unit/`: Argon2id hashing, JWT strict verification, SHA-256 evidence hashing, untrusted-content isolation, fail-closed LLM & sandbox-only connector checks.
- `backend/tests/integration/test_health_api.py`: liveness, readiness, security headers, `X-Request-ID`.
- `backend/tests/integration/test_auth_api.py`: login, `/me`, refresh, logout, RBAC enforcement, unauthenticated rejection.
- `backend/tests/integration/test_database_architecture.py`: exact 34-table schema, RBAC assignments, case ownership/membership, cross-case composite FK blocking, `ON DELETE RESTRICT`, Alembic `0001 -> 0002 -> 0003` upgrade/downgrade.
- `backend/tests/integration/test_auth_security.py`: user-enumeration prevention, disabled accounts, refresh-token hashing & rotation, refresh-token reuse detection & session revocation, cookie CSRF double-submit check, multi-session listing/single revoke/logout-all, password change & single-use/expired reset tokens, user CRUD/status/role endpoints, privilege-escalation guard, case-level UUID-guessing protection, rate limiting (`429`), `/api/health/security`, oversized body (`413`).
- `frontend/src/test/App.test.tsx`: live readiness rendering & protected-route redirects.

## Commands

```powershell
# Backend tests & lint (isolated in-memory SQLite + temp migration DB)
cd backend
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\ruff.exe check app tests migrations

# Frontend typecheck, tests & build
cd ..\frontend
npm run typecheck
npm test
npm run build
```

## Implemented vs Deployment-Dependent Boundary

- **Implemented & Tested Locally:** Argon2id, JWT w/ `sid`, persistent hashed sessions, refresh rotation & reuse detection, cookie+CSRF check, password reset flow (with `dev_capture`), RBAC & case-level guards, rate-limit interface (memory), security headers, request-size guard, audit logging, Alembic `0003` (SQLite + offline Postgres DDL).
- **Deployment-Dependent (Requires Live Infrastructure):** Live PostgreSQL 16 migration execution (`docker compose up --build`), distributed Redis rate limiter for multi-replica deployments, production SMTP/SES email adapter, TLS termination + HSTS enforcement at ALB/Nginx, and MFA (TOTP/WebAuthn).
