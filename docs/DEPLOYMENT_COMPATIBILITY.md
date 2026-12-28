# Deployment Compatibility (Vercel, Render & Neon PostgreSQL)

Prepared for **Prompt 10** (no deployment performed in Prompt 09).

- **Frontend (Vercel)**: `frontend/vercel.json` configures SPA routing rewrites. Set `VITE_API_URL` to the Render backend URL. Never put backend secrets in `VITE_*` variables.
- **Backend (Render)**: `render.yaml` defines a free-tier Python web service running `uvicorn app.main:app --host 0.0.0.0 --port $PORT` with health check `/api/v1/health/live`. Free-tier Render services sleep after inactivity and have ephemeral local disk (use persistent/S3-compatible storage when scaling).
- **Database (Neon PostgreSQL)**: Configure `DATABASE_URL` with SSL (`?sslmode=require`). Alembic migrations remain the authoritative schema strategy (never `create_all`).
- **Local Development**: Continues working identically with local PostgreSQL, local storage, and optional Ollama LLM (`LLM_PROVIDER=ollama`, no API key required).
