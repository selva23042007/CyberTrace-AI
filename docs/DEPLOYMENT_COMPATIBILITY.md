# Deployment Compatibility (Local PostgreSQL Architecture)

## Active Database Architecture
CyberTrace AI uses **local PostgreSQL** exclusively on the host machine (`postgresql+psycopg://...`, SQLAlchemy 2.x, Alembic migrations at head `0007_postgres_storage_objects`). No hosted cloud database (Neon, Supabase, Railway, or Render PostgreSQL) is configured or required.

- **Database (Local PostgreSQL)**: Configure `DATABASE_URL` in `backend/.env` pointing to your local PostgreSQL instance. Alembic migrations remain the authoritative schema strategy (never `create_all`).
- **Backend (FastAPI)**: Run locally via `uvicorn app.main:app --host 127.0.0.1 --port 8000` (health probes: `/health` and `/ready`).
- **Frontend (React + Vite)**: Run locally via `npm run dev` (`http://127.0.0.1:5173`, proxying `/api` to `http://127.0.0.1:8000`) or build static assets with `npm run build` (`frontend/dist/`).
- **AI Provider**: OpenRouter strictly pinned to `nvidia/nemotron-3.5-super-vl:free` (or `LLM_PROVIDER=none` for deterministic-only operation).
- **Evidence Storage**: Local filesystem (`EVIDENCE_STORAGE_BACKEND=local`) or PostgreSQL BYTEA (`EVIDENCE_STORAGE_BACKEND=postgres`).

## Cloud Hosting Limitation (Why Render/Vercel Are Deferred)
A cloud-hosted **Render** backend **cannot** reach a PostgreSQL server listening on `127.0.0.1` on a local Windows computer. Never expose local PostgreSQL publicly, disable database authentication, or configure unsafe router port forwarding.

### Safe Local-Only Architecture (Recommended, \$0/mo)
Run all three tiers on the same machine (or private LAN/Docker Compose stack):
- **Frontend:** Vite dev server (`127.0.0.1:5173`) or built static bundle served locally (`vite preview` / nginx)
- **Backend:** FastAPI / Uvicorn (`127.0.0.1:8000`)
- **Database:** Local PostgreSQL 18 (`127.0.0.1:5544/cybertrace`)

Keep `render.yaml` and `frontend/vercel.json` dormant until a reachable database host is explicitly approved in the future.
