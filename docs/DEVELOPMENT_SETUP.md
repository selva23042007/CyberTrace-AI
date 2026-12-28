# Development Setup Guide

## Prerequisites

- **Node.js** 22+ (tested on `v24.16.0`) and **npm** 10+
- **Python** 3.12–3.14 (Docker uses Python 3.12 Slim; `uv` recommended locally)
- **PostgreSQL** 16 (or Docker Desktop with Compose v2/v5)
- **Git** 2.40+

## 1. Environment Configuration

Copy the template and replace placeholder secrets:

```powershell
Copy-Item .env.example .env
uv run python scripts/generate_secrets.py
```

Paste the generated `JWT_SECRET_KEY` and `POSTGRES_PASSWORD` into `.env`, and update `DATABASE_URL` to match `POSTGRES_PASSWORD`.

## 2. Full Stack via Docker Compose

```powershell
docker compose up --build
```

Docker Compose will:
1. Start PostgreSQL 16 and wait until healthy.
2. Run the one-shot `migrate` service (`alembic upgrade head`).
3. Start the FastAPI `backend` service on `http://127.0.0.1:8000`.
4. Build and serve the React/Vite `frontend` SPA via unprivileged Nginx on `http://127.0.0.1:8080`.

Seed baseline RBAC roles (and optionally a local bootstrap admin configured **via environment variables**):

```powershell
$env:BOOTSTRAP_ADMIN_EMAIL = "admin@synthetic.local"
$env:BOOTSTRAP_ADMIN_PASSWORD = "<strong-12+-char-password>"
# run inside backend virtualenv or container
python scripts/seed_dev.py
```

## 3. Local Backend Setup (Without Docker)

```powershell
cd backend
uv venv --python 3.12   # or your local Python 3.12-3.14 interpreter
uv pip install -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Run backend tests and lint checks:

```powershell
cd backend
pytest
ruff check app tests
```

> **Note:** Unit and API integration tests use an isolated in-memory SQLite database with SQLite foreign-key enforcement (`PRAGMA foreign_keys=ON`) so they execute rapidly without requiring a running PostgreSQL server. PostgreSQL-specific migration and `JSONB` verification MUST also be run against a live PostgreSQL 16 instance before releases.

## 4. Local Frontend Setup

```powershell
cd frontend
npm install
npm run dev
```

Vite proxies `/api` requests to `http://127.0.0.1:8000`.

Run frontend checks:

```powershell
cd frontend
npm run typecheck
npm test
npm run build
```

## 5. Key Environment Variables

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `APP_ENV` | Yes | `development` | `development` \| `testing` \| `staging` \| `production` |
| `JWT_SECRET_KEY` | Yes | — | CSPRNG secret (`>= 32` chars); placeholders rejected in staging/prod |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | No | `15` | Short-lived access token TTL |
| `JWT_REFRESH_TOKEN_EXPIRE_DAYS` | No | `7` | Refresh token TTL |
| `CORS_ALLOWED_ORIGINS` | Yes | localhost origins | Comma-separated allowlist (wildcard `*` forbidden) |
| `DATABASE_URL` | Yes | PostgreSQL URL | SQLAlchemy 2.x connection URI (`postgresql+psycopg://...`) |
| `LLM_PROVIDER` | No | `none` | `none` \| `openai` \| `anthropic` \| `gemini` \| `ollama` \| `custom` |
| `CONNECTORS_ENABLED` | No | `false` | Keeps authorized sandbox connectors disabled until configured |
| `CONNECTORS_REQUIRE_SANDBOX_MODE` | Yes | `true` | Must stay `true` in staging/production |
| `VITE_API_BASE_URL` | No | `/api/v1` | Public frontend API base URL (never place secrets in `VITE_*`) |
