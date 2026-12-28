#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${REPO_ROOT}/backend"

echo "Applying Alembic migrations (upgrade head)..."
alembic upgrade head
echo "Migrations applied successfully."
