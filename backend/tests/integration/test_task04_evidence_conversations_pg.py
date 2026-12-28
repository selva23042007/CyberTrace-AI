"""PostgreSQL-native integration tests for Task 04: Evidence Vault & Conversations API."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.audit_log import AuditLog
from app.models.case import Case
from app.models.connector import ConnectedAccount, Platform
from app.models.conversation import ConversationEvent
from app.models.enums import (
    CasePriority,
    CaseStatus,
    ConnectionStatus,
    ConversationStatus,
    IntegrityStatus,
    SenderType,
    VerificationResult,
)
from app.models.evidence import Evidence
from app.services.storage import LocalEvidenceStorage, set_evidence_storage_override

TEST_PASSWORD = "CyberTrace#Strong2026!"


def _login_headers(client: TestClient, email: str, password: str = TEST_PASSWORD) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, f"Login failed for {email}: {resp.text}"
    token = resp.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _seed_case(
    db_session: Session,
    *,
    owner_id: uuid.UUID,
    assigned_to: uuid.UUID | None = None,
    suffix: str = "000001",
) -> Case:
    case = Case(
        case_reference=f"CYB-2026-{suffix}",
        title=f"Synthetic Task 04 Case {suffix}",
        description="Authorized synthetic investigation case.",
        case_type="upi_fraud",
        priority=CasePriority.HIGH.value,
        status=CaseStatus.OPEN.value,
        created_by=owner_id,
        assigned_to=assigned_to,
    )
    db_session.add(case)
    db_session.commit()
    db_session.refresh(case)
    return case


def _seed_connected_account(db_session: Session, suffix: str = "1") -> ConnectedAccount:
    platform = Platform(
        platform_name=f"Synthetic Sandbox {suffix}",
        platform_type="sandbox_chat",
        integration_method="synthetic_api",
        is_enabled=True,
    )
    db_session.add(platform)
    db_session.flush()
    account = ConnectedAccount(
        platform_id=platform.id,
        display_name=f"Sandbox Handle {suffix}",
        external_account_id=f"acct-{suffix}-{uuid.uuid4().hex[:8]}",
        connection_status=ConnectionStatus.CONNECTED.value,
    )
    db_session.add(account)
    db_session.commit()
    db_session.refresh(account)
    return account


@pytest.fixture()
def isolated_storage(tmp_path: Path):
    storage = LocalEvidenceStorage(tmp_path / "evidence_vault")
    set_evidence_storage_override(storage)
    try:
        yield storage, tmp_path / "evidence_vault"
    finally:
        set_evidence_storage_override(None)


def test_evidence_upload_hash_download_verify_and_audit(
    client: TestClient,
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
    isolated_storage,  # type: ignore[no-untyped-def]
) -> None:
    senior = make_user(
        email="senior-ev@example.org",
        password=TEST_PASSWORD,
        roles=["senior_investigator"],
    )
    case = _seed_case(db_session, owner_id=senior.id, suffix="040001")
    headers = _login_headers(client, senior.email)

    payload = b"synthetic evidence log line 1\nsynthetic evidence log line 2\n"
    expected_sha256 = hashlib.sha256(payload).hexdigest()

    upload_resp = client.post(
        f"/api/v1/cases/{case.id}/evidence",
        headers=headers,
        files={"file": ("../unsafe path/sample_log.txt", payload, "text/plain")},
        data={"evidence_type": "transcript"},
    )
    assert upload_resp.status_code == 201, upload_resp.text
    meta = upload_resp.json()["data"]
    evidence_id = meta["id"]
    assert meta["sha256_hash"] == expected_sha256
    assert meta["file_size"] == len(payload)
    assert meta["mime_type"] == "text/plain"
    assert meta["file_name"] == "sample_log.txt"
    assert meta["integrity_status"] == IntegrityStatus.RECORDED.value
    # Storage location must NEVER be exposed in API responses.
    assert "storage_location" not in meta

    # List paginated evidence for the case.
    list_resp = client.get(
        f"/api/v1/cases/{case.id}/evidence?page=1&page_size=10",
        headers=headers,
    )
    assert list_resp.status_code == 200
    assert list_resp.json()["data"]["pagination"]["total"] == 1

    # Authorized download returns exact bytes and SHA-256 header.
    dl_resp = client.get(f"/api/v1/evidence/{evidence_id}/download", headers=headers)
    assert dl_resp.status_code == 200
    assert dl_resp.content == payload
    assert dl_resp.headers["x-evidence-sha256"] == expected_sha256
    assert dl_resp.headers["x-content-type-options"] == "nosniff"

    # Integrity verification succeeds (match -> verified).
    verify_resp = client.post(f"/api/v1/evidence/{evidence_id}/verify", headers=headers)
    assert verify_resp.status_code == 200, verify_resp.text
    vdata = verify_resp.json()["data"]
    assert vdata["verification_result"] == VerificationResult.MATCH.value
    assert vdata["expected_hash"] == expected_sha256
    assert vdata["calculated_hash"] == expected_sha256

    refreshed_resp = client.get(f"/api/v1/evidence/{evidence_id}", headers=headers)
    assert refreshed_resp.status_code == 200
    assert refreshed_resp.json()["data"]["integrity_status"] == IntegrityStatus.VERIFIED.value

    # Verification history recorded.
    hist_resp = client.get(f"/api/v1/evidence/{evidence_id}/verifications", headers=headers)
    assert hist_resp.status_code == 200
    assert len(hist_resp.json()["data"]) == 1

    # Export manifest includes deterministic SHA-256.
    export_resp = client.get(f"/api/v1/cases/{case.id}/evidence/export", headers=headers)
    assert export_resp.status_code == 200, export_resp.text
    manifest = export_resp.json()["data"]
    assert manifest["item_count"] == 1
    assert len(manifest["manifest_sha256"]) == 64
    assert "do not independently" in manifest["notice"].lower()

    # Audit log entries created in PostgreSQL.
    actions = {
        row.action
        for row in db_session.scalars(
            select(AuditLog).where(AuditLog.case_id == case.id)
        ).all()
    }
    assert "evidence.upload" in actions
    assert "evidence.download" in actions
    assert "evidence.verify" in actions
    assert "evidence.export_manifest" in actions


def test_evidence_validation_rejections(
    client: TestClient,
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
    isolated_storage,  # type: ignore[no-untyped-def]
) -> None:
    investigator = make_user(
        email="inv-val@example.org",
        password=TEST_PASSWORD,
        roles=["investigator"],
    )
    case = _seed_case(db_session, owner_id=investigator.id, suffix="040002")
    headers = _login_headers(client, investigator.email)

    # 1. Invalid extension rejected.
    bad_ext = client.post(
        f"/api/v1/cases/{case.id}/evidence",
        headers=headers,
        files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400
    assert bad_ext.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"

    # 2. MIME / magic-byte mismatch rejected (fake PDF).
    fake_pdf = client.post(
        f"/api/v1/cases/{case.id}/evidence",
        headers=headers,
        files={"file": ("fake.pdf", b"not actually a pdf", "application/pdf")},
    )
    assert fake_pdf.status_code == 400
    assert fake_pdf.json()["error"]["code"] == "MIME_SIGNATURE_MISMATCH"

    # 3. Declared MIME vs extension mismatch rejected.
    mime_ext = client.post(
        f"/api/v1/cases/{case.id}/evidence",
        headers=headers,
        files={"file": ("notes.txt", b"hello world", "application/json")},
    )
    assert mime_ext.status_code == 400
    assert mime_ext.json()["error"]["code"] == "MIME_EXTENSION_MISMATCH"

    # 4. Oversized file rejected with 413.
    max_bytes = get_settings().evidence_max_file_size_bytes
    oversized = b"A" * (max_bytes + 1)
    big_resp = client.post(
        f"/api/v1/cases/{case.id}/evidence",
        headers=headers,
        files={"file": ("too_big.txt", oversized, "text/plain")},
    )
    assert big_resp.status_code == 413
    assert big_resp.json()["error"]["code"] == "FILE_TOO_LARGE"


def test_evidence_integrity_mismatch_detection(
    client: TestClient,
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
    isolated_storage,  # type: ignore[no-untyped-def]
) -> None:
    _, vault_dir = isolated_storage
    investigator = make_user(
        email="inv-tamper@example.org",
        password=TEST_PASSWORD,
        roles=["investigator"],
    )
    case = _seed_case(db_session, owner_id=investigator.id, suffix="040003")
    headers = _login_headers(client, investigator.email)

    original = b'{"synthetic": true, "event": "clean"}'
    resp = client.post(
        f"/api/v1/cases/{case.id}/evidence",
        headers=headers,
        files={"file": ("event.json", original, "application/json")},
    )
    assert resp.status_code == 201
    evidence_id = uuid.UUID(resp.json()["data"]["id"])

    # Corrupt stored bytes out-of-band to simulate tampering / bit-rot.
    item = db_session.get(Evidence, evidence_id)
    assert item is not None
    stored_path = vault_dir / item.storage_location
    stored_path.write_bytes(b'{"synthetic": true, "event": "TAMPERED"}')

    verify_resp = client.post(f"/api/v1/evidence/{evidence_id}/verify", headers=headers)
    assert verify_resp.status_code == 200
    assert verify_resp.json()["data"]["verification_result"] == VerificationResult.MISMATCH.value

    detail = client.get(f"/api/v1/evidence/{evidence_id}", headers=headers)
    assert detail.json()["data"]["integrity_status"] == IntegrityStatus.MISMATCH.value


def test_evidence_cross_case_idor_and_unauthorized_access(
    client: TestClient,
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
    isolated_storage,  # type: ignore[no-untyped-def]
) -> None:
    inv_a = make_user(email="inv-a-ev@example.org", password=TEST_PASSWORD, roles=["investigator"])
    inv_b = make_user(email="inv-b-ev@example.org", password=TEST_PASSWORD, roles=["investigator"])
    viewer = make_user(email="viewer-ev@example.org", password=TEST_PASSWORD, roles=["viewer"])
    case_a = _seed_case(db_session, owner_id=inv_a.id, suffix="040004")

    headers_a = _login_headers(client, inv_a.email)
    headers_b = _login_headers(client, inv_b.email)
    headers_viewer = _login_headers(client, viewer.email)

    upload = client.post(
        f"/api/v1/cases/{case_a.id}/evidence",
        headers=headers_a,
        files={"file": ("secret.txt", b"case A confidential synthetic text", "text/plain")},
    )
    assert upload.status_code == 201
    evidence_id = upload.json()["data"]["id"]

    # Unauthenticated request rejected.
    assert client.get(f"/api/v1/evidence/{evidence_id}").status_code == 401

    # Unrelated investigator receives non-disclosing 404.
    assert client.get(f"/api/v1/evidence/{evidence_id}", headers=headers_b).status_code == 404
    dl_b = client.get(f"/api/v1/evidence/{evidence_id}/download", headers=headers_b)
    assert dl_b.status_code == 404
    ver_b = client.post(f"/api/v1/evidence/{evidence_id}/verify", headers=headers_b)
    assert ver_b.status_code == 404
    assert client.get(f"/api/v1/cases/{case_a.id}/evidence", headers=headers_b).status_code == 404

    # Viewer lacks evidence.read permission.
    viewer_resp = client.get(f"/api/v1/evidence/{evidence_id}", headers=headers_viewer)
    assert viewer_resp.status_code in {403, 404}


def test_conversation_messages_provenance_dedup_and_lifecycle_controls(
    client: TestClient,
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    senior = make_user(
        email="senior-conv@example.org",
        password=TEST_PASSWORD,
        roles=["senior_investigator"],
    )
    inv_b = make_user(
        email="inv-b-conv@example.org",
        password=TEST_PASSWORD,
        roles=["investigator"],
    )
    case = _seed_case(db_session, owner_id=senior.id, suffix="040005")
    account = _seed_connected_account(db_session, suffix="conv1")

    headers = _login_headers(client, senior.email)
    headers_b = _login_headers(client, inv_b.email)

    # Create conversation.
    conv_resp = client.post(
        f"/api/v1/cases/{case.id}/conversations",
        headers=headers,
        json={
            "connected_account_id": str(account.id),
            "external_conversation_id": "sandbox-thread-001",
        },
    )
    assert conv_resp.status_code == 201, conv_resp.text
    conv_id = conv_resp.json()["data"]["id"]
    assert conv_resp.json()["data"]["conversation_status"] == ConversationStatus.OPEN.value

    # List conversations for case.
    list_conv = client.get(f"/api/v1/cases/{case.id}/conversations", headers=headers)
    assert list_conv.status_code == 200
    assert list_conv.json()["data"]["pagination"]["total"] == 1

    # Append two messages out of order to verify chronological retrieval.
    t1 = datetime(2026, 5, 1, 10, 0, tzinfo=UTC)
    t2 = t1 + timedelta(minutes=5)
    m2_resp = client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=headers,
        json={
            "external_message_id": "ext-msg-002",
            "sender_type": SenderType.SANDBOX_AGENT.value,
            "message_content": "Synthetic acknowledgment message.",
            "sent_at": t2.isoformat(),
            "source_metadata": {"source": "synthetic_harness"},
        },
    )
    assert m2_resp.status_code == 201, m2_resp.text

    m1_resp = client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=headers,
        json={
            "external_message_id": "ext-msg-001",
            "sender_type": SenderType.EXTERNAL_PARTICIPANT.value,
            "sender_external_id": "participant-01",
            "message_content": "Synthetic initial contact.",
            "sent_at": t1.isoformat(),
            "source_metadata": {"source": "synthetic_harness", "untrusted": True},
        },
    )
    assert m1_resp.status_code == 201, m1_resp.text
    m1_id = m1_resp.json()["data"]["id"]

    # Duplicate external_message_id rejected with 409.
    dup_resp = client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=headers,
        json={
            "external_message_id": "ext-msg-001",
            "sender_type": SenderType.EXTERNAL_PARTICIPANT.value,
            "message_content": "Duplicate attempt.",
            "sent_at": t1.isoformat(),
        },
    )
    assert dup_resp.status_code == 409

    # Chronological listing preserves original messages and metadata.
    msgs_resp = client.get(
        f"/api/v1/conversations/{conv_id}/messages?page=1&page_size=10",
        headers=headers,
    )
    assert msgs_resp.status_code == 200
    items = msgs_resp.json()["data"]["items"]
    assert len(items) == 2
    assert items[0]["external_message_id"] == "ext-msg-001"
    assert items[0]["source_metadata"]["untrusted"] is True
    assert items[1]["external_message_id"] == "ext-msg-002"

    # Cross-case access denied (non-disclosing 404).
    assert client.get(f"/api/v1/conversations/{conv_id}", headers=headers_b).status_code == 404
    msgs_b = client.get(f"/api/v1/conversations/{conv_id}/messages", headers=headers_b)
    assert msgs_b.status_code == 404
    assert client.get(f"/api/v1/messages/{m1_id}", headers=headers_b).status_code == 404

    # Pause -> Resume -> Stop -> reject Resume & message append -> Archive.
    pause_resp = client.post(
        f"/api/v1/conversations/{conv_id}/pause",
        headers=headers,
        json={"reason": "Supervisor review pause"},
    )
    assert pause_resp.status_code == 200
    assert pause_resp.json()["data"]["conversation_status"] == ConversationStatus.PAUSED.value

    resume_resp = client.post(
        f"/api/v1/conversations/{conv_id}/resume",
        headers=headers,
        json={"reason": "Approved to continue"},
    )
    assert resume_resp.status_code == 200
    assert resume_resp.json()["data"]["conversation_status"] == ConversationStatus.OPEN.value

    # Invalid direct archive from OPEN rejected with 409.
    invalid_arch = client.post(
        f"/api/v1/conversations/{conv_id}/archive",
        headers=headers,
        json={"reason": "Skipping stop"},
    )
    assert invalid_arch.status_code == 409

    # Stop conversation.
    stop_resp = client.post(
        f"/api/v1/conversations/{conv_id}/stop",
        headers=headers,
        json={"reason": "Engagement scope ended"},
    )
    assert stop_resp.status_code == 200
    assert stop_resp.json()["data"]["conversation_status"] == ConversationStatus.CLOSED.value

    # Stopped conversation cannot be resumed or appended to.
    resume_stopped = client.post(f"/api/v1/conversations/{conv_id}/resume", headers=headers)
    assert resume_stopped.status_code == 409
    blocked_msg = client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=headers,
        json={
            "external_message_id": "ext-msg-after-stop",
            "sender_type": SenderType.SANDBOX_AGENT.value,
            "message_content": "Should be blocked.",
            "sent_at": (t2 + timedelta(minutes=1)).isoformat(),
        },
    )
    assert blocked_msg.status_code == 409

    # Archive succeeds after stop.
    arch_resp = client.post(
        f"/api/v1/conversations/{conv_id}/archive",
        headers=headers,
        json={"reason": "Case closed archiving"},
    )
    assert arch_resp.status_code == 200
    assert arch_resp.json()["data"]["conversation_status"] == ConversationStatus.ARCHIVED.value

    # Conversation lifecycle events persisted.
    events = db_session.scalars(
        select(ConversationEvent).where(ConversationEvent.conversation_id == uuid.UUID(conv_id))
    ).all()
    event_types = {e.event_type for e in events}
    assert {
        "conversation.created",
        "conversations.pause",
        "conversations.resume",
        "conversations.stop",
        "conversations.archive",
    }.issubset(event_types)
