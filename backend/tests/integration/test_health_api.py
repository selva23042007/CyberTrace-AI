"""Integration tests for operational health endpoints and security headers."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_liveness_probe_and_security_headers(client: TestClient) -> None:
    res = client.get("/api/v1/health/live", headers={"X-Request-ID": "req-test-123"})
    assert res.status_code == 200
    assert res.headers["X-Request-ID"] == "req-test-123"
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"
    body = res.json()
    assert body["success"] is True
    assert body["data"]["status"] == "alive"
    assert body["meta"]["request_id"] == "req-test-123"


def test_readiness_probe_reports_honest_unconfigured_dependencies(
    client: TestClient,
    monkeypatch,  # type: ignore[no-untyped-def]
) -> None:
    from app.core.config import get_settings

    monkeypatch.setenv("LLM_PROVIDER", "none")
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    get_settings.cache_clear()
    try:
        res = client.get("/api/v1/health/ready")
        assert res.status_code == 200
        checks = res.json()["data"]["checks"]
        assert checks["database"]["status"] == "ok"
        assert checks["llm_provider"]["status"] == "unconfigured"
        assert checks["platform_connectors"]["status"] == "unconfigured"
    finally:
        get_settings.cache_clear()
