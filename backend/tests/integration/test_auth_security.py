"""Comprehensive security tests for Task 03 auth, sessions, RBAC, and API hardening."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_case_access
from app.core.config import get_settings
from app.core.exceptions import AuthorizationError
from app.models.audit_log import AuditLog
from app.models.auth import AuthenticationSession, LoginAttempt, PasswordResetToken
from app.models.user import Role
from app.security.hashing import sha256_bytes
from app.security.rate_limit import get_rate_limiter
from app.security.rbac import Permission
from app.services.case_service import CaseService
from app.services.email_service import get_dev_capture_email_provider


def _login(client: TestClient, email: str, password: str) -> dict[str, object]:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["data"]  # type: ignore[no-any-return]


def test_generic_errors_prevent_user_enumeration_and_block_disabled(
    client: TestClient,
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    make_user(
        email="disabled@example.org",
        password="ValidPassword123",
        roles=["analyst"],
        is_active=False,
    )
    unknown = client.post(
        "/api/auth/login", json={"email": "missing@example.org", "password": "ValidPassword123"}
    )
    disabled = client.post(
        "/api/auth/login", json={"email": "disabled@example.org", "password": "ValidPassword123"}
    )
    assert unknown.status_code == 401
    assert disabled.status_code == 401
    assert unknown.json()["error"]["message"] == disabled.json()["error"]["message"]

    attempts = list(db_session.scalars(select(LoginAttempt)).all())
    assert len(attempts) == 2
    assert all(not a.succeeded for a in attempts)


def test_refresh_rotation_reuse_detection_and_session_revocation(
    client: TestClient,
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    make_user(email="rotator@example.org", password="ValidPassword123", roles=["investigator"])

    first = _login(client, "rotator@example.org", "ValidPassword123")
    old_refresh = str(first["refresh_token"])
    session_id = str(first["session_id"])

    # Raw refresh token must NEVER be stored in database.
    stored = db_session.query(AuthenticationSession).first()
    assert stored is not None
    assert stored.refresh_token_hash != old_refresh
    assert stored.refresh_token_hash == sha256_bytes(old_refresh.encode("utf-8"))

    # Rotate once -> succeeds.
    rot_res = client.post("/api/auth/refresh", json={"refresh_token": old_refresh})
    assert rot_res.status_code == 200
    rotated = rot_res.json()["data"]
    assert rotated["refresh_token"] != old_refresh

    # Presenting OLD refresh token triggers reuse detection and revokes the session!
    reuse_res = client.post("/api/auth/refresh", json={"refresh_token": old_refresh})
    assert reuse_res.status_code == 401
    assert "reuse" in reuse_res.json()["error"]["message"].lower()

    # Subsequent requests with either the rotated access token or refresh token fail!
    me_after = client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {rotated['access_token']}"}
    )
    assert me_after.status_code == 401

    after_refresh = client.post(
        "/api/auth/refresh", json={"refresh_token": rotated["refresh_token"]}
    )
    assert after_refresh.status_code == 401

    reuse_audit = db_session.scalar(
        select(AuditLog).where(
            AuditLog.action == "auth.refresh_reuse_detected",
            AuditLog.resource_id == session_id,
        )
    )
    assert reuse_audit is not None


def test_cookie_refresh_enforces_csrf_header(client: TestClient, make_user) -> None:  # type: ignore[no-untyped-def]
    make_user(email="cookieuser@example.org", password="ValidPassword123", roles=["analyst"])
    res = client.post(
        "/api/auth/login",
        json={"email": "cookieuser@example.org", "password": "ValidPassword123"},
    )
    assert res.status_code == 200
    assert "cybertrace_refresh" in client.cookies
    csrf = client.cookies.get("cybertrace_csrf")
    assert csrf

    # Without CSRF header -> 403.
    missing_csrf = client.post("/api/auth/refresh")
    assert missing_csrf.status_code == 403

    # With matching CSRF header -> 200.
    ok_csrf = client.post("/api/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert ok_csrf.status_code == 200


def test_multi_session_listing_logout_all_and_single_revoke(
    client: TestClient,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    make_user(email="multi@example.org", password="ValidPassword123", roles=["investigator"])
    s1 = _login(client, "multi@example.org", "ValidPassword123")
    s2 = _login(client, "multi@example.org", "ValidPassword123")
    s3 = _login(client, "multi@example.org", "ValidPassword123")

    h1 = {"Authorization": f"Bearer {s1['access_token']}"}
    sessions_res = client.get("/api/auth/sessions", headers=h1)
    assert sessions_res.status_code == 200
    assert len(sessions_res.json()["data"]) == 3

    # Revoke single session (s2).
    del_res = client.delete(f"/api/auth/sessions/{s2['session_id']}", headers=h1)
    assert del_res.status_code == 200
    s2_hdr = {"Authorization": f"Bearer {s2['access_token']}"}
    assert client.get("/api/auth/me", headers=s2_hdr).status_code == 401

    # Logout all except current (revokes s3, keeps s1).
    out_all = client.post("/api/auth/logout-all?keep_current=true", headers=h1)
    assert out_all.status_code == 200
    assert out_all.json()["data"]["revoked_sessions"] == 1
    assert client.get("/api/auth/me", headers=h1).status_code == 200
    s3_hdr = {"Authorization": f"Bearer {s3['access_token']}"}
    assert client.get("/api/auth/me", headers=s3_hdr).status_code == 401


def test_password_change_and_single_use_reset_revoke_sessions(
    client: TestClient,
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    make_user(email="pwd@example.org", password="OldPassword123", roles=["investigator"])
    s1 = _login(client, "pwd@example.org", "OldPassword123")
    s2 = _login(client, "pwd@example.org", "OldPassword123")

    h1 = {"Authorization": f"Bearer {s1['access_token']}"}
    chg = client.post(
        "/api/auth/change-password",
        headers=h1,
        json={"current_password": "OldPassword123", "new_password": "NewPassword456"},
    )
    assert chg.status_code == 200
    # Other session (s2) revoked after password change.
    s2_hdr = {"Authorization": f"Bearer {s2['access_token']}"}
    assert client.get("/api/auth/me", headers=s2_hdr).status_code == 401

    # Forgot password (generic 200 for unknown too).
    unk = client.post("/api/auth/forgot-password", json={"email": "nobody@example.org"})
    known = client.post("/api/auth/forgot-password", json={"email": "pwd@example.org"})
    assert unk.status_code == 200 and known.status_code == 200
    assert unk.json()["message"] == known.json()["message"]

    captured = get_dev_capture_email_provider().sent_messages
    assert len(captured) == 1
    raw_token = captured[0].reset_token

    # Reset token is stored hashed, never plaintext.
    token_row = db_session.scalar(select(PasswordResetToken))
    assert token_row is not None
    assert token_row.token_hash != raw_token

    # Complete reset -> revokes s1 too!
    reset_res = client.post(
        "/api/auth/reset-password",
        json={"token": raw_token, "new_password": "ResetPassword789"},
    )
    assert reset_res.status_code == 200
    assert client.get("/api/auth/me", headers=h1).status_code == 401

    # Single-use enforcement: reusing token fails.
    reuse_reset = client.post(
        "/api/auth/reset-password",
        json={"token": raw_token, "new_password": "AnotherPassword999"},
    )
    assert reuse_reset.status_code == 401

    # Expired token fails.
    expired_raw = "expired-synthetic-reset-token-123456"
    db_session.add(
        PasswordResetToken(
            user_id=token_row.user_id,
            token_hash=sha256_bytes(expired_raw.encode("utf-8")),
            expires_at=datetime.now(UTC) - timedelta(minutes=5),
        )
    )
    db_session.commit()
    exp_res = client.post(
        "/api/auth/reset-password",
        json={"token": expired_raw, "new_password": "AnotherPassword999"},
    )
    assert exp_res.status_code == 401


def test_rbac_user_role_endpoints_and_privilege_escalation_guard(
    client: TestClient,
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    admin = make_user(email="super@example.org", password="AdminPassword123", roles=["admin"])
    senior = make_user(
        email="senior@example.org", password="SeniorPassword123", roles=["senior_investigator"]
    )
    analyst = make_user(
        email="readonly@example.org", password="AnalystPassword123", roles=["analyst"]
    )
    admin_tok = _login(client, admin.email, "AdminPassword123")["access_token"]
    senior_tok = _login(client, senior.email, "SeniorPassword123")["access_token"]
    analyst_tok = _login(client, analyst.email, "AnalystPassword123")["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}
    senior_hdr = {"Authorization": f"Bearer {senior_tok}"}
    analyst_hdr = {"Authorization": f"Bearer {analyst_tok}"}

    # Senior investigator can read users/roles/permissions but cannot disable users or manage roles.
    assert client.get("/api/users/", headers=senior_hdr).status_code == 200
    assert client.get("/api/roles/", headers=senior_hdr).status_code == 200
    assert client.get("/api/permissions/", headers=senior_hdr).status_code == 200
    assert (
        client.patch(
            f"/api/users/{analyst.id}/status",
            headers=senior_hdr,
            json={"is_active": False},
        ).status_code
        == 403
    )

    # Read-only analyst cannot read users or audit logs.
    assert client.get("/api/users/", headers=analyst_hdr).status_code == 403
    assert client.get("/api/audit-logs", headers=analyst_hdr).status_code == 403

    # Admin updates profile, assigns/removes role, disables account, and sensitive fields excluded.
    detail = client.get(f"/api/users/{analyst.id}", headers=admin_hdr)
    assert detail.status_code == 200
    assert "password_hash" not in detail.json()["data"]

    patch_res = client.patch(
        f"/api/users/{analyst.id}", headers=admin_hdr, json={"full_name": "Updated Analyst"}
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["data"]["full_name"] == "Updated Analyst"

    reviewer_role = db_session.scalar(select(Role).where(Role.name == "reviewer"))
    assert reviewer_role is not None
    assert (
        client.post(
            f"/api/users/{analyst.id}/roles",
            headers=admin_hdr,
            json={"role_id": str(reviewer_role.id)},
        ).status_code
        == 200
    )
    assert (
        client.delete(
            f"/api/users/{analyst.id}/roles/{reviewer_role.id}", headers=admin_hdr
        ).status_code
        == 200
    )

    # Disabling analyst revokes their active session immediately.
    dis_res = client.patch(
        f"/api/users/{analyst.id}/status", headers=admin_hdr, json={"is_active": False}
    )
    assert dis_res.status_code == 200
    assert client.get("/api/auth/me", headers=analyst_hdr).status_code == 401


def test_case_level_authorization_blocks_uuid_guessing(
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    owner = make_user(
        email="caseowner@example.org", password="ValidPassword123", roles=["investigator"]
    )
    other = make_user(
        email="otherinv@example.org", password="ValidPassword123", roles=["investigator"]
    )
    admin = make_user(email="caseadmin@example.org", password="ValidPassword123", roles=["admin"])

    case = CaseService(db_session).create_case(
        case_reference="CT-AUTH-001",
        title="Restricted Case",
        case_type="sandbox",
        created_by=owner.id,
    )
    checker = require_case_access(required_permission=Permission.CASES_READ)

    assert checker(case_id=case.id, current_user=owner, db=db_session).id == case.id
    assert checker(case_id=case.id, current_user=admin, db=db_session).id == case.id
    with pytest.raises(AuthorizationError):
        checker(case_id=case.id, current_user=other, db=db_session)


def test_rate_limiting_and_security_health_endpoint(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sec_res = client.get("/api/health/security")
    assert sec_res.status_code == 200
    data = sec_res.json()["data"]
    assert data["password_hash_algorithm"] == "argon2id"
    assert data["rate_limit_distributed"] is False

    settings = get_settings()
    monkeypatch.setattr(settings, "rate_limit_login_max_attempts", 2)
    get_rate_limiter().reset()

    creds = {"email": "rl@example.org", "password": "BadPassword1"}
    r1 = client.post("/api/auth/login", json=creds)
    r2 = client.post("/api/auth/login", json=creds)
    r3 = client.post("/api/auth/login", json=creds)
    assert r1.status_code == 401
    assert r2.status_code == 401
    assert r3.status_code == 429
    assert "Retry-After" in r3.headers


def test_oversized_request_body_rejected(client: TestClient) -> None:
    res = client.post(
        "/api/auth/login",
        content=b"x" * 100,
        headers={
            "Content-Type": "application/json",
            "Content-Length": str(10_000_000),
        },
    )
    assert res.status_code == 413
