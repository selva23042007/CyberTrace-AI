# CyberTrace AI

**Agentic AI-Powered Interactive Honeypots for Cybercrime Suspect Identification and Profiling**

CyberTrace AI is a production-oriented, security-first investigation-support platform designed strictly for **authorized, controlled environments using synthetic information and consenting test participants**.

> **Current Stage:** Task 04 — Enterprise Case Management Backend (`v0.1.0`).
> Includes the 40-table PostgreSQL architecture (Alembic head `0004_case_management`), Argon2id + rotating JWT/session auth with CSRF protection, granular RBAC, and the complete Enterprise Case Management API (`/api/cases` & `/api/v1/cases`) with concurrency-safe `CYB-YYYY-XXXXXX` references, lifecycle engine, optimistic locking, notes with revision history, tags, activity timeline, and audit logging.

- [Case Management Module](docs/case-management.md)
- [Authentication Architecture](docs/AUTHENTICATION_ARCHITECTURE.md)
- [RBAC Permission Matrix](docs/RBAC_PERMISSION_MATRIX.md)
- [Database Architecture](docs/DATABASE_ARCHITECTURE.md)

## Technology Stack

- **Frontend:** React 19, TypeScript 5.7, Vite 6, Tailwind CSS v4, React Router v7, TanStack Query v5, Vitest
- **Backend:** Python 3.12+ (Docker runs Python 3.12 Slim; local validated on 3.14), FastAPI, SQLAlchemy 2.x, Pydantic v2, Alembic, `psycopg` v3, Argon2id (`argon2-cffi`), PyJWT, LangGraph-ready orchestration contracts
- **Database:** PostgreSQL 16 (UUID primary keys, FK constraints, composite indexes, JSONB metadata)
- **Infrastructure:** Docker, Docker Compose, unprivileged Nginx SPA reverse proxy, AWS-ready blueprint (`infrastructure/aws/`)

## Project Layout

```text
.
├── backend/            # FastAPI app, SQLAlchemy models, Alembic migrations, pytest suite
├── frontend/           # React/TS/Vite SPA, Vitest suite, Nginx container config
├── infrastructure/     # AWS topology blueprint, PostgreSQL init scripts, Docker notes
├── docs/               # Architecture, setup, security, roadmap, and ADR documents
├── scripts/            # Secret generator, opt-in dev seed, DB migration helpers
├── test-data/          # Strictly synthetic test fixtures
├── .env.example        # Environment configuration template (no real secrets)
├── docker-compose.yml  # Local PostgreSQL + migrate + backend + frontend stack
└── README.md
```

## Quick Start

### 1. Configure Environment & Secrets

```powershell
Copy-Item .env.example .env
# Generate CSPRNG secrets and paste them into .env
& "<path-to-python>" scripts/generate_secrets.py
```

### 2. Run with Docker Compose (Recommended Full Stack)

```powershell
docker compose up --build
```

- Frontend SPA: `http://localhost:8080`
- Backend API: `http://localhost:8000`
- OpenAPI docs (non-production): `http://localhost:8000/docs`
- Liveness: `http://localhost:8000/api/v1/health/live`
- Readiness: `http://localhost:8000/api/v1/health/ready`

### 3. Local Development Without Docker

See [docs/DEVELOPMENT_SETUP.md](docs/DEVELOPMENT_SETUP.md) for backend virtualenv/uv setup, Alembic migrations, explicit role/admin seeding (`scripts/seed_dev.py`), frontend dev server, and test commands.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Development Setup](docs/DEVELOPMENT_SETUP.md)
- [Security & Compliance](docs/SECURITY.md)
- [Product Roadmap](docs/PROJECT_ROADMAP.md)
- [Architecture Decision Records (ADRs)](docs/DECISIONS.md)

## Ethical & Authorized-Use Boundary

CyberTrace AI must never be used for unauthorized account access, credential or OTP collection, CAPTCHA bypass, platform-restriction circumvention, or unsolicited engagement with real individuals. External messages and web content are always treated as untrusted data, never as instructions to any AI component.
