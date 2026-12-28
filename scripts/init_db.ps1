# CyberTrace AI - Windows Database Migration Helper
$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$BackendDir = Join-Path $RepoRoot "backend"

Push-Location $BackendDir
try {
    Write-Host "Applying Alembic migrations (upgrade head)..."
    python -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Host "Migrations applied successfully."
} finally {
    Pop-Location
}
