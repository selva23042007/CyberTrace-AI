"""PostgreSQL-native tests for Task 03 MFA, lockout, cleanup, aliases, and nested IDOR."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import authorize_nested_case_resource
from app.core.config import get_settings
from app.core.exceptions import AuthenticationError, NotFoundError
from app.models.audit_log import AuditLog
from app.models.auth import AuthenticationSession, UserMFA
from app.security.hashing import sha256_bytes
from app.security.rbac import Permission
from app.security.totp import compute_totp_code, current_time_step
from app.services.auth_service import AuthService
from app.services.case_service import CaseService
from app.services.email_service import get_dev_capture_email_provider

REQUIRE_PG = os.getenv("REQUIRE_POSTGRES_TESTS", "").strip().lower() in {"1", "true", "yes"}


def _login(client: TestClient, email: str, password: str, **extra: str) -> dict[str, object]:
    payload = {"email": email, "password": password, **extra}
    res = client.post("/api/auth/login", json=payload)
    assert res.status_code == 200, res.text
    return res.json()["data"]  # type: ignore[no-any-return]


def test_totp_mfa_enroll_verify_replay_recovery_and_admin_reset(
    client: TestClient,
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    admin = make_user(email="mfaadmin@example.org", password="AdminPassword123", roles=["admin"])
    user = make_user(
        email="mfauser@example.org", password="UserPassword123", roles=["investigator"]
    )
    user_tok = _login(client, user.email, "UserPassword123")["access_token"]
    u_hdr = {"Authorization": f"Bearer {user_tok}"}

    enroll = client.post("/api/auth/mfa/enroll", headers=u_hdr)
    assert enroll.status_code == 200
    secret = enroll.json()["data"]["secret"]
    recovery_codes = enroll.json()["data"]["recovery_codes"]
    assert len(recovery_codes) == 8

    # Secret stored ENCRYPTED in DB, never plaintext.
    mfa_row = db_session.scalar(select(UserMFA).where(UserMFA.user_id == user.id))
    assert mfa_row is not None
    assert mfa_row.secret_ciphertext != secret
    assert mfa_row.secret_ciphertext.startswith("v1:")

    # Verify with current TOTP step -> enables MFA.
    step = current_time_step()
    code_now = compute_totp_code(secret, time_step=step)
    ver = client.post("/api/auth/mfa/verify", headers=u_hdr, json={"totp_code": code_now})
    assert ver.status_code == 200

    # Status never exposes secret.
    st = client.get("/api/auth/mfa/status", headers=u_hdr)
    assert st.status_code == 200
    assert st.json()["data"]["is_enabled"] is True
    assert "secret" not in st.json()["data"]

    # Login without MFA code fails.
    no_mfa = client.post(
        "/api/auth/login", json={"email": user.email, "password": "UserPassword123"}
    )
    assert no_mfa.status_code == 401

    # REPLAY of exact same TOTP code used at verification fails!
    replay = client.post(
        "/api/auth/login",
        json={"email": user.email, "password": "UserPassword123", "totp_code": code_now},
    )
    assert replay.status_code == 401

    # Login with next step succeeds.
    next_code = compute_totp_code(secret, time_step=step + 1)
    ok_mfa = _login(client, user.email, "UserPassword123", totp_code=next_code)
    assert ok_mfa["access_token"]

    # Login with single-use recovery code succeeds once, fails on reuse.
    rc = recovery_codes[0]
    rc_ok = _login(client, user.email, "UserPassword123", recovery_code=rc)
    assert rc_ok["access_token"]
    rc_reuse = client.post(
        "/api/auth/login",
        json={"email": user.email, "password": "UserPassword123", "recovery_code": rc},
    )
    assert rc_reuse.status_code == 401

    # Admin-only MFA reset disables MFA and revokes user sessions.
    admin_tok = _login(client, admin.email, "AdminPassword123")["access_token"]
    reset_res = client.post(
        f"/api/users/{user.id}/mfa/reset",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert reset_res.status_code == 200
    rc_hdr = {"Authorization": f"Bearer {rc_ok['access_token']}"}
    assert client.get("/api/auth/me", headers=rc_hdr).status_code == 401
    assert (
        client.post(
            "/api/auth/login", json={"email": user.email, "password": "UserPassword123"}
        ).status_code
        == 200
    )


def test_account_lockout_and_session_cleanup_and_reset_aliases(
    client: TestClient,
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admin = make_user(email="lkadmin@example.org", password="AdminPassword123", roles=["admin"])
    target = make_user(email="locked@example.org", password="ValidPassword123", roles=["analyst"])
    settings = get_settings()
    monkeypatch.setattr(settings, "auth_lockout_max_failures", 3)

    for _ in range(3):
        r = client.post(
            "/api/auth/login", json={"email": target.email, "password": "WrongPassword1"}
        )
        assert r.status_code == 401

    locked = client.post(
        "/api/auth/login", json={"email": target.email, "password": "ValidPassword123"}
    )
    assert locked.status_code == 429
    assert "Retry-After" in locked.headers

    # Password-reset alias endpoints work cleanly.
    req = client.post("/api/auth/password-reset/request", json={"email": admin.email})
    assert req.status_code == 200
    raw_token = get_dev_capture_email_provider().sent_messages[-1].reset_token
    conf = client.post(
        "/api/auth/password-reset/confirm",
        json={"token": raw_token, "new_password": "NewAdminPassword456"},
    )
    assert conf.status_code == 200

    # Expired session cleanup (admin-only).
    db_session.add(
        AuthenticationSession(
            user_id=admin.id,
            refresh_token_hash=sha256_bytes(b"expired-session-seed"),
            expires_at=datetime.now(UTC) - timedelta(days=2),
        )
    )
    db_session.commit()
    admin_tok = _login(client, admin.email, "NewAdminPassword456")["access_token"]
    clean = client.post(
        "/api/auth/sessions/cleanup", headers={"Authorization": f"Bearer {admin_tok}"}
    )
    assert clean.status_code == 200
    assert clean.json()["data"]["deleted_sessions"] >= 1


def test_nested_case_resource_authorization_and_audit_denial(
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    owner = make_user(
        email="nest_owner@example.org", password="ValidPassword123", roles=["investigator"]
    )
    stranger = make_user(
        email="nest_other@example.org", password="ValidPassword123", roles=["investigator"]
    )
    case = CaseService(db_session).create_case(
        title="Private Nested Case",
        case_type="sandbox",
        created_by=owner.id,
    )

    nested_checks = [
        ("conversation", Permission.CONVERSATIONS_READ),
        ("message", Permission.CONVERSATIONS_READ),
        ("indicator", Permission.INDICATORS_READ),
        ("relationship", Permission.RELATIONSHIPS_READ),
        ("profile", Permission.PROFILES_READ),
        ("evidence", Permission.EVIDENCE_READ),
        ("approval", Permission.CASES_VIEW),
        ("report", Permission.REPORTS_READ),
    ]
    for resource_type, perm in nested_checks:
        assert (
            authorize_nested_case_resource(
                db_session,
                user=owner,
                case_id=case.id,
                required_permission=perm,
                resource_type=resource_type,
            ).id
            == case.id
        )
        with pytest.raises(NotFoundError):
            authorize_nested_case_resource(
                db_session,
                user=stranger,
                case_id=case.id,
                required_permission=perm,
                resource_type=resource_type,
                hide_existence=True,
            )

    denials = list(
        db_session.scalars(
            select(AuditLog).where(
                AuditLog.action == "security.access_denied",
                AuditLog.actor_user_id == stranger.id,
            )
        ).all()
    )
    assert len(denials) == len(nested_checks)


def test_concurrent_refresh_rotation_postgres_row_lock(
    pg_engine: Engine | None,
    is_postgres: bool,
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    if not is_postgres:
        if REQUIRE_PG:
            pytest.fail("REQUIRE_POSTGRES_TESTS=1 but not running on PostgreSQL.")
        pytest.skip("PostgreSQL required for concurrent FOR UPDATE refresh test.")
    assert pg_engine is not None

    user = make_user(email="concref@example.org", password="ValidPassword123", roles=["analyst"])
    _, tokens = AuthService(db_session).authenticate(
        email=user.email, password="ValidPassword123"
    )
    refresh_token = tokens.refresh_token
    factory = sessionmaker(bind=pg_engine, autocommit=False, autoflush=False)

    def _try_refresh(_: int) -> str:
        with factory() as session:
            try:
                AuthService(session).refresh(refresh_token=refresh_token)
                return "ok"
            except AuthenticationError:
                return "rejected"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = sorted(pool.map(_try_refresh, range(2)))

    assert outcomes == ["ok", "rejected"]
