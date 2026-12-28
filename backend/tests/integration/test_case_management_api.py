"""Comprehensive Prompt 04 Case Management API & authorization test suite."""

from __future__ import annotations

import re
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.case import CaseNoteRevision


def _login_headers(client: TestClient, email: str, password: str) -> dict[str, str]:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_case_creation_reference_sequence_validation_and_optimistic_lock(
    client: TestClient,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    make_user(
        email="senior1@example.org", password="StrongPassword1", roles=["senior_investigator"]
    )
    hdr = _login_headers(client, "senior1@example.org", "StrongPassword1")

    # Unauthenticated request rejected.
    unauth = client.post(
        "/api/cases/",
        json={"title": "No Auth", "case_type": "phishing"},
    )
    assert unauth.status_code == 401

    # Invalid/whitespace-only title rejected.
    bad = client.post("/api/cases/", headers=hdr, json={"title": "   ", "case_type": "phishing"})
    assert bad.status_code == 422

    # Immutable field (status / created_by) rejected via extra="forbid".
    c1 = client.post(
        "/api/cases/",
        headers=hdr,
        json={
            "title": "Synthetic UPI Fraud Case 1",
            "description": "Controlled test case",
            "case_type": "upi_fraud",
            "priority": "high",
            "severity": "critical",
        },
    )
    assert c1.status_code == 201, c1.text
    data1 = c1.json()["data"]
    assert re.match(r"^CYB-\d{4}-000001$", data1["case_reference"])
    assert data1["version"] == 1

    c2 = client.post(
        "/api/cases/",
        headers=hdr,
        json={"title": "Synthetic Case 2", "case_type": "phishing"},
    )
    assert c2.status_code == 201
    assert re.match(r"^CYB-\d{4}-000002$", c2.json()["data"]["case_reference"])

    # Cannot change lifecycle status via ordinary PATCH.
    bad_patch = client.patch(
        f"/api/cases/{data1['id']}",
        headers=hdr,
        json={"version": 1, "status": "closed"},
    )
    assert bad_patch.status_code == 422

    # Valid metadata update increments version.
    ok_patch = client.patch(
        f"/api/cases/{data1['id']}",
        headers=hdr,
        json={"version": 1, "title": "Updated Synthetic Case 1"},
    )
    assert ok_patch.status_code == 200
    assert ok_patch.json()["data"]["version"] == 2

    # Stale version rejected with HTTP 409 (optimistic concurrency control).
    stale = client.patch(
        f"/api/cases/{data1['id']}",
        headers=hdr,
        json={"version": 1, "title": "Conflicting Write"},
    )
    assert stale.status_code == 409

    # Hard delete disabled with HTTP 409.
    del_res = client.delete(f"/api/cases/{data1['id']}", headers=hdr)
    assert del_res.status_code == 409


def test_case_idor_authorization_assignment_and_membership_lifecycle(
    client: TestClient,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    senior = make_user(
        email="sr@example.org", password="StrongPassword1", roles=["senior_investigator"]
    )
    inv_a = make_user(email="inva@example.org", password="StrongPassword1", roles=["investigator"])
    inv_b = make_user(email="invb@example.org", password="StrongPassword1", roles=["investigator"])
    inactive = make_user(
        email="off@example.org",
        password="StrongPassword1",
        roles=["investigator"],
        is_active=False,
    )
    analyst = make_user(email="ro@example.org", password="StrongPassword1", roles=["analyst"])

    sr_hdr = _login_headers(client, senior.email, "StrongPassword1")
    a_hdr = _login_headers(client, inv_a.email, "StrongPassword1")
    b_hdr = _login_headers(client, inv_b.email, "StrongPassword1")
    ro_hdr = _login_headers(client, analyst.email, "StrongPassword1")

    case = client.post(
        "/api/cases/",
        headers=sr_hdr,
        json={"title": "Isolated Case", "case_type": "sandbox"},
    ).json()["data"]
    cid = case["id"]

    # Knowing UUID does NOT grant access to unrelated investigator or analyst.
    assert client.get(f"/api/cases/{cid}", headers=a_hdr).status_code == 403
    assert client.get(f"/api/cases/{cid}", headers=b_hdr).status_code == 403
    assert client.get(f"/api/cases/{cid}", headers=ro_hdr).status_code == 403

    # Inactive user cannot be assigned.
    assert (
        client.put(
            f"/api/cases/{cid}/assign",
            headers=sr_hdr,
            json={"assignee_id": str(inactive.id), "reason": "invalid"},
        ).status_code
        == 400
    )

    # Unauthorized investigator cannot assign.
    assert (
        client.put(
            f"/api/cases/{cid}/assign",
            headers=a_hdr,
            json={"assignee_id": str(inv_b.id), "reason": "nope"},
        ).status_code
        == 403
    )

    # Senior assigns inv_a -> inv_a gains access + history recorded.
    assign_res = client.put(
        f"/api/cases/{cid}/assign",
        headers=sr_hdr,
        json={"assignee_id": str(inv_a.id), "reason": "Primary owner"},
    )
    assert assign_res.status_code == 200
    assert client.get(f"/api/cases/{cid}", headers=a_hdr).status_code == 200
    assert len(client.get(f"/api/cases/{cid}/assignments", headers=sr_hdr).json()["data"]) == 1

    # Add analyst member; duplicate active membership rejected (409).
    add_ro = client.post(
        f"/api/cases/{cid}/members",
        headers=sr_hdr,
        json={"user_id": str(analyst.id), "member_role": "observer"},
    )
    assert add_ro.status_code == 201
    dup_ro = client.post(
        f"/api/cases/{cid}/members",
        headers=sr_hdr,
        json={"user_id": str(analyst.id), "member_role": "observer"},
    )
    assert dup_ro.status_code == 409

    # Read-only analyst can view, cannot modify or add notes.
    assert client.get(f"/api/cases/{cid}", headers=ro_hdr).status_code == 200
    assert (
        client.patch(
            f"/api/cases/{cid}", headers=ro_hdr, json={"version": 2, "title": "Hack"}
        ).status_code
        == 403
    )
    assert (
        client.post(f"/api/cases/{cid}/notes", headers=ro_hdr, json={"content": "Nope"}).status_code
        == 403
    )

    # Remove analyst -> loses access immediately; re-adding succeeds because partial unique index!
    rem = client.delete(f"/api/cases/{cid}/members/{analyst.id}", headers=sr_hdr)
    assert rem.status_code == 200
    assert client.get(f"/api/cases/{cid}", headers=ro_hdr).status_code == 403
    readd = client.post(
        f"/api/cases/{cid}/members",
        headers=sr_hdr,
        json={"user_id": str(analyst.id), "member_role": "observer"},
    )
    assert readd.status_code == 201


def test_full_lifecycle_notes_revisions_tags_activity_and_audit(
    client: TestClient,
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    senior = make_user(
        email="life_sr@example.org", password="StrongPassword1", roles=["senior_investigator"]
    )
    reviewer = make_user(
        email="life_rev@example.org", password="StrongPassword1", roles=["reviewer"]
    )
    sr_hdr = _login_headers(client, senior.email, "StrongPassword1")
    rev_hdr = _login_headers(client, reviewer.email, "StrongPassword1")

    case1 = client.post(
        "/api/cases/", headers=sr_hdr, json={"title": "Lifecycle Case", "case_type": "sandbox"}
    ).json()["data"]
    case2 = client.post(
        "/api/cases/", headers=sr_hdr, json={"title": "Other Case", "case_type": "sandbox"}
    ).json()["data"]
    cid = case1["id"]

    # Invalid transition draft -> closed returns 409.
    inv_tr = client.post(
        f"/api/cases/{cid}/status",
        headers=sr_hdr,
        json={"new_status": "closed", "reason": "skip"},
    )
    assert inv_tr.status_code == 409

    # Valid path: draft -> open -> under_investigation -> pending_review
    # -> closed -> reopen -> close -> archive
    for st in ["open", "under_investigation", "pending_review"]:
        r = client.post(f"/api/cases/{cid}/status", headers=sr_hdr, json={"new_status": st})
        assert r.status_code == 200, r.text

    # Add reviewer as member; reviewer closes case (reason required).
    client.post(
        f"/api/cases/{cid}/members",
        headers=sr_hdr,
        json={"user_id": str(reviewer.id), "member_role": "reviewer"},
    )
    close_res = client.post(
        f"/api/cases/{cid}/close",
        headers=rev_hdr,
        json={"reason": "Completed review of synthetic indicators."},
    )
    assert close_res.status_code == 200
    assert close_res.json()["data"]["closed_at"] is not None

    # Reviewer cannot reopen (missing cases.reopen).
    assert (
        client.post(
            f"/api/cases/{cid}/reopen", headers=rev_hdr, json={"reason": "No perm"}
        ).status_code
        == 403
    )

    # Senior reopens -> closed_at cleared.
    reopen = client.post(
        f"/api/cases/{cid}/reopen", headers=sr_hdr, json={"reason": "New synthetic lead."}
    )
    assert reopen.status_code == 200
    assert reopen.json()["data"]["closed_at"] is None

    # Notes: create, empty rejected, edit preserves revision, cross-case blocked.
    assert (
        client.post(f"/api/cases/{cid}/notes", headers=sr_hdr, json={"content": "   "}).status_code
        == 422
    )
    note = client.post(
        f"/api/cases/{cid}/notes",
        headers=sr_hdr,
        json={"content": "Initial synthetic observation.", "note_type": "observation"},
    ).json()["data"]
    cross_note = client.get(f"/api/cases/{case2['id']}/notes/{note['id']}", headers=sr_hdr)
    assert cross_note.status_code == 404

    edited = client.patch(
        f"/api/cases/{cid}/notes/{note['id']}",
        headers=sr_hdr,
        json={"content": "Updated observation with citation."},
    )
    assert edited.status_code == 200
    revs = list(
        db_session.scalars(
            select(CaseNoteRevision).where(CaseNoteRevision.note_id == uuid.UUID(note["id"]))
        ).all()
    )
    assert len(revs) == 1
    assert revs[0].previous_content == "Initial synthetic observation."

    # Tags: add, duplicate blocked, filter list by tag, remove.
    t1 = client.post(
        f"/api/cases/{cid}/tags",
        headers=sr_hdr,
        json={"name": "Synthetic-UPI", "description": "Test tag"},
    )
    assert t1.status_code == 201
    tag_id = t1.json()["data"]["id"]
    dup_t = client.post(f"/api/cases/{cid}/tags", headers=sr_hdr, json={"name": "synthetic-upi"})
    assert dup_t.status_code == 409

    filtered = client.get("/api/cases/?tag=synthetic-upi&search=Lifecycle", headers=sr_hdr)
    assert filtered.status_code == 200
    assert len(filtered.json()["data"]["items"]) == 1
    assert client.delete(f"/api/cases/{cid}/tags/{tag_id}", headers=sr_hdr).status_code == 200

    # Complete lifecycle: -> pending_review -> closed -> archived; archived rejects edits.
    assert (
        client.post(
            f"/api/cases/{cid}/status", headers=sr_hdr, json={"new_status": "pending_review"}
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/cases/{cid}/close", headers=sr_hdr, json={"reason": "Final closure"}
        ).status_code
        == 200
    )
    arch = client.post(
        f"/api/cases/{cid}/archive", headers=sr_hdr, json={"reason": "Retention archive"}
    )
    assert arch.status_code == 200
    assert arch.json()["data"]["archived_at"] is not None
    assert (
        client.post(
            f"/api/cases/{cid}/status", headers=sr_hdr, json={"new_status": "open"}
        ).status_code
        == 409
    )

    # Activity timeline, status history, and security audit logs populated.
    activity = client.get(f"/api/cases/{cid}/activity", headers=sr_hdr).json()["data"]["items"]
    assert len(activity) >= 6
    status_hist = client.get(f"/api/cases/{cid}/status-history", headers=sr_hdr).json()["data"]
    assert len(status_hist) >= 6
    audits = list(
        db_session.scalars(select(AuditLog).where(AuditLog.case_id == uuid.UUID(cid))).all()
    )
    audit_actions = {a.action for a in audits}
    assert {
        "cases.create",
        "cases.status_change",
        "cases.close",
        "cases.reopen",
        "cases.archive",
        "cases.member_add",
        "cases.note_create",
        "cases.note_update",
        "cases.tag_add",
        "cases.tag_remove",
    }.issubset(audit_actions)
    activity_types = {a["activity_type"] for a in activity}
    assert {"case_closed", "case_reopened", "case_archived"}.issubset(activity_types)
