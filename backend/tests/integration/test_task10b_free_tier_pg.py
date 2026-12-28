"""PostgreSQL-native tests for Task 10B: BYTEA persistence, quotas & /health /ready."""

from __future__ import annotations

import hashlib
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.exceptions import AppError
from app.models.case import Case
from app.models.enums import CasePriority, CaseStatus, VerificationResult
from app.services.storage import PostgresEvidenceStorage, set_evidence_storage_override

TEST_PASSWORD = "CyberTrace#Strong2026!"


def _login_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": TEST_PASSWORD})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _seed_case(db_session: Session, *, owner_id: uuid.UUID, suffix: str = "100001") -> Case:
    case = Case(
        case_reference=f"CYB-2026-{suffix}",
        title=f"Free-Tier Persistence Case {suffix}",
        description="Synthetic PostgreSQL BYTEA persistence test case.",
        case_type="other",
        priority=CasePriority.HIGH.value,
        status=CaseStatus.OPEN.value,
        created_by=owner_id,
    )
    db_session.add(case)
    db_session.commit()
    db_session.refresh(case)
    return case


def test_postgres_bytea_storage_persistence_quota_and_size_limits(
    pg_engine,  # type: ignore[no-untyped-def]
    is_postgres: bool,
    db_session: Session,
) -> None:
    if not is_postgres or pg_engine is None:
        pytest.skip("PostgreSQL BYTEA test requires PostgreSQL.")

    sf = sessionmaker(bind=pg_engine, autocommit=False, autoflush=False, expire_on_commit=False)

    # Small quota / max object size to verify enforcement deterministically.
    storage = PostgresEvidenceStorage(session_factory=sf, max_object_bytes=1024, quota_bytes=1500)
    payload = b"persistent synthetic bytes surviving backend restarts"
    key = storage.put_bytes(payload)
    assert storage.exists(key) is True

    # Simulate backend restart/redeploy with a brand-new storage instance.
    restarted_storage = PostgresEvidenceStorage(
        session_factory=sf, max_object_bytes=1024, quota_bytes=1500
    )
    assert restarted_storage.get_bytes(key) == payload

    # Oversized single object rejected with 413.
    with pytest.raises(AppError) as exc_big:
        restarted_storage.put_bytes(b"X" * 2048)
    assert exc_big.value.status_code == 413
    assert exc_big.value.code == "FILE_TOO_LARGE"

    # Quota exhaustion rejected with 507.
    restarted_storage.put_bytes(b"A" * 900)
    with pytest.raises(AppError) as exc_quota:
        restarted_storage.put_bytes(b"B" * 900)
    assert exc_quota.value.status_code == 507
    assert exc_quota.value.code == "STORAGE_QUOTA_EXCEEDED"


def test_evidence_and_bundle_persist_in_postgres_and_health_ready_endpoints(
    client: TestClient,
    pg_engine,  # type: ignore[no-untyped-def]
    is_postgres: bool,
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    if not is_postgres or pg_engine is None:
        pytest.skip("PostgreSQL test required.")

    sf = sessionmaker(bind=pg_engine, autocommit=False, autoflush=False, expire_on_commit=False)
    set_evidence_storage_override(PostgresEvidenceStorage(session_factory=sf))
    try:
        senior = make_user(
            email="senior-10b@example.org",
            password=TEST_PASSWORD,
            roles=["senior_investigator"],
        )
        other = make_user(
            email="other-10b@example.org",
            password=TEST_PASSWORD,
            roles=["investigator"],
        )
        case = _seed_case(db_session, owner_id=senior.id, suffix="100001")
        headers = _login_headers(client, senior.email)
        headers_other = _login_headers(client, other.email)

        # Upload evidence -> stored inside PostgreSQL BYTEA table.
        data = b"neon persistent synthetic evidence record"
        expected_sha = hashlib.sha256(data).hexdigest()
        up = client.post(
            f"/api/v1/cases/{case.id}/evidence",
            headers=headers,
            files={"file": ("neon_ev.txt", data, "text/plain")},
        )
        assert up.status_code == 201, up.text
        ev_id = up.json()["data"]["id"]

        # Verify integrity against PostgreSQL BYTEA bytes.
        ver = client.post(f"/api/v1/evidence/{ev_id}/verify", headers=headers)
        assert ver.status_code == 200
        assert ver.json()["data"]["verification_result"] == VerificationResult.MATCH.value

        dl = client.get(f"/api/v1/evidence/{ev_id}/download", headers=headers)
        assert dl.status_code == 200
        assert dl.content == data
        assert dl.headers["x-evidence-sha256"] == expected_sha

        # Cross-case isolation enforced.
        dl_other = client.get(f"/api/v1/evidence/{ev_id}/download", headers=headers_other)
        assert dl_other.status_code == 404

        # Report & ZIP bundle persisted inside PostgreSQL BYTEA.
        bundle = client.post(f"/api/v1/cases/{case.id}/evidence-bundles", headers=headers)
        assert bundle.status_code == 201
        bundle_id = bundle.json()["data"]["id"]
        dl_b = client.get(f"/api/v1/evidence-bundles/{bundle_id}/download", headers=headers)
        assert dl_b.status_code == 200
        assert dl_b.content[:2] == b"PK"

        # Root /health and /ready endpoints report accurate, secret-free posture.
        h_resp = client.get("/health")
        assert h_resp.status_code == 200
        assert h_resp.json()["status"] == "ok"

        r_resp = client.get("/ready")
        assert r_resp.status_code == 200
        r_data = r_resp.json()
        assert r_data["status"] == "ready"
        assert r_data["database"] == "connected"
        assert r_data["evidence_storage_backend"] == "postgres"
        assert "password" not in r_resp.text.lower()
        assert "secret" not in r_resp.text.lower()
    finally:
        set_evidence_storage_override(None)
