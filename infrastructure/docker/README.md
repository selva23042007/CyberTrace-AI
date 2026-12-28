# Docker Infrastructure Notes

Local orchestration lives in the root `docker-compose.yml`:

- `postgres` (`postgres:16-alpine`): Primary relational database with persistent volume and healthcheck.
- `migrate` (profile `tools`, or run automatically as a dependency): Executes `alembic upgrade head` once before the backend accepts traffic.
- `backend` (FastAPI): Non-root container exposing port `8000` (healthchecked at `/api/v1/health/live`).
- `frontend` (React/Vite built into `nginx:1.27-alpine`): Unprivileged SPA container exposing port `8080` with `/api/` reverse-proxy to `backend`.

Never bake `.env` files, API keys, or private keys into Docker images. Pass runtime configuration via environment variables or secret mounts.
