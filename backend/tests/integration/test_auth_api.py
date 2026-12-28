"""Integration tests for authentication, RBAC, user provisioning, and audit logs."""

from __future__ import annotations

from fastapi.testclient import TestClient


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    tokens = res.json()["data"]
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def test_login_me_refresh_logout_flow(client: TestClient, make_user) -> None:  # type: ignore[no-untyped-def]
    make_user(
        email="investigator@example.org",
        password="ValidPassword123",
        full_name="Test Investigator",
        roles=["investigator"],
    )

    bad = client.post(
        "/api/v1/auth/login",
        json={"email": "investigator@example.org", "password": "WrongPassword1"},
    )
    assert bad.status_code == 401
    assert bad.json()["success"] is False

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "investigator@example.org", "password": "ValidPassword123"},
    )
    assert login_res.status_code == 200
    tokens = login_res.json()["data"]
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    me_res = client.get("/api/v1/auth/me", headers=headers)
    assert me_res.status_code == 200
    me = me_res.json()["data"]
    assert me["email"] == "investigator@example.org"
    assert "investigator" in me["roles"]
    assert "cases.read" in me["permissions"]
    assert "cases.update" in me["permissions"]

    refresh_res = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refresh_res.status_code == 200
    refreshed = refresh_res.json()["data"]
    assert "access_token" in refreshed

    logout_res = client.post(
        "/api/v1/auth/logout",
        headers={
            "Authorization": f"Bearer {refreshed['access_token']}",
            "X-CSRF-Token": refreshed["csrf_token"],
        },
    )
    assert logout_res.status_code == 200


def test_rbac_enforcement_on_users_audit_and_modules(
    client: TestClient,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    make_user(email="viewer@example.org", password="ViewerPassword1", roles=["viewer"])
    make_user(email="admin@example.org", password="AdminPassword1", roles=["admin"])

    viewer_headers = _login(client, "viewer@example.org", "ViewerPassword1")
    admin_headers = _login(client, "admin@example.org", "AdminPassword1")

    # Viewer can read module catalog but cannot manage users or inspect audit logs.
    assert client.get("/api/v1/system/modules", headers=viewer_headers).status_code == 200
    assert client.get("/api/v1/users", headers=viewer_headers).status_code == 403
    assert client.get("/api/v1/audit-logs", headers=viewer_headers).status_code == 403

    # Admin can provision a new user and inspect audit trail.
    create_res = client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "analyst@example.org",
            "full_name": "Synthetic Analyst",
            "password": "AnalystPassword1",
            "roles": ["analyst"],
        },
    )
    assert create_res.status_code == 201
    assert create_res.json()["data"]["roles"] == ["analyst"]

    # Duplicate email returns 409 conflict.
    dup_res = client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "analyst@example.org",
            "full_name": "Duplicate Analyst",
            "password": "AnalystPassword1",
            "roles": ["analyst"],
        },
    )
    assert dup_res.status_code == 409

    # Audit log captures user creation and login events.
    audit_res = client.get("/api/v1/audit-logs", headers=admin_headers)
    assert audit_res.status_code == 200
    actions = {item["action"] for item in audit_res.json()["data"]["items"]}
    assert "auth.login" in actions
    assert "users.create" in actions


def test_unauthenticated_requests_rejected(client: TestClient) -> None:
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/system/modules").status_code == 401
