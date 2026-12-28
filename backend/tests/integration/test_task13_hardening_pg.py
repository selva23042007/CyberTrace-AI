"""PostgreSQL-native regression tests for Prompt 13 system hardening & security audit."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.connectors.registry import ConnectorRegistry, set_connector_registry_override
from app.connectors.synthetic import SyntheticTestConnector
from app.connectors.telegram import TelegramBotConnector
from app.core.logging import _redact_mapping
from app.models.case import Case
from app.models.connector import ConnectedAccount, Platform
from app.models.conversation import Conversation, Message
from app.models.enums import (
    CasePriority,
    CaseStatus,
    ConnectionStatus,
    ConversationStatus,
    SenderType,
)
from app.services.evidence_service import EvidenceService

TEST_PASSWORD = "CyberTrace#Strong2026!"
TG_SECRET = "tg-hardening-secret-xyz"


def _login_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": TEST_PASSWORD})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _seed_case_message(
    db_session: Session, *, owner_id: uuid.UUID, suffix: str
) -> tuple[Case, Conversation, Message]:
    case = Case(
        case_reference=f"CYB-2026-{suffix}",
        title=f"Hardening Case {suffix}",
        description="Synthetic hardening verification case.",
        case_type="other",
        priority=CasePriority.MEDIUM.value,
        status=CaseStatus.OPEN.value,
        created_by=owner_id,
    )
    db_session.add(case)
    db_session.flush()
    platform = Platform(
        platform_name=f"hard_plat_{suffix}",
        platform_type="sandbox_chat",
        integration_method="webhook_api",
        is_enabled=True,
    )
    db_session.add(platform)
    db_session.flush()
    acct = ConnectedAccount(
        platform_id=platform.id,
        display_name=f"hard_acct_{suffix}",
        external_account_id=f"hard_ext_{suffix}",
        connection_status=ConnectionStatus.CONNECTED.value,
    )
    db_session.add(acct)
    db_session.flush()
    conv = Conversation(
        case_id=case.id,
        connected_account_id=acct.id,
        external_conversation_id=f"hard_conv_{suffix}",
        conversation_status=ConversationStatus.OPEN.value,
    )
    db_session.add(conv)
    db_session.flush()
    msg = Message(
        conversation_id=conv.id,
        external_message_id=f"hard_msg_{suffix}",
        sender_type=SenderType.SANDBOX_AGENT.value,
        message_content="Synthetic hardening reply.",
        sent_at=datetime.now(UTC),
    )
    db_session.add(msg)
    db_session.commit()
    db_session.refresh(case)
    db_session.refresh(conv)
    db_session.refresh(msg)
    return case, conv, msg


def test_security_headers_and_log_redaction(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert resp.headers.get("Cache-Control") == "no-store"
    assert resp.headers.get("Content-Security-Policy") == (
        "default-src 'none'; frame-ancestors 'none'"
    )

    redacted = _redact_mapping(
        {
            "openrouter_api_key": "sk-or-secret",
            "telegram_bot_token": "123:ABC",
            "telegram_webhook_secret": "whsec",
            "chat_id": "999001",
            "safe_field": "visible",
        }
    )
    assert redacted["openrouter_api_key"] == "[REDACTED]"
    assert redacted["telegram_bot_token"] == "[REDACTED]"
    assert redacted["telegram_webhook_secret"] == "[REDACTED]"
    assert redacted["chat_id"] == "[REDACTED]"
    assert redacted["safe_field"] == "visible"


def test_telegram_webhook_blocks_unauthorized_chat_id(client: TestClient) -> None:
    reg = ConnectorRegistry()
    reg.register(SyntheticTestConnector())
    reg.register(
        TelegramBotConnector(
            bot_token="123456:MOCKED_TOKEN_NOT_REAL",
            webhook_secret=TG_SECRET,
            allowed_chat_ids="999001",
        )
    )
    set_connector_registry_override(reg)
    try:
        resp = client.post(
            "/api/v1/connectors/telegram/webhook",
            json={
                "update_id": 5005,
                "message": {
                    "message_id": 50,
                    "date": 1750000000,
                    "chat": {"id": 888777},
                    "from": {"id": 11},
                    "text": "Unauthorized sender attempt",
                },
            },
            headers={"X-Telegram-Bot-Api-Secret-Token": TG_SECRET},
        )
        assert resp.status_code == 403
        assert "888777" not in resp.text
        assert TG_SECRET not in resp.text
    finally:
        set_connector_registry_override(None)


def test_permanent_rejection_and_sent_immutability(
    client: TestClient,
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    senior = make_user(
        email="senior-hardening@example.org",
        password=TEST_PASSWORD,
        roles=["senior_investigator"],
    )
    _, _, msg_rejected = _seed_case_message(db_session, owner_id=senior.id, suffix="130001")
    _, _, msg_sent = _seed_case_message(db_session, owner_id=senior.id, suffix="130002")
    headers = _login_headers(client, senior.email)

    reg = ConnectorRegistry()
    reg.register(SyntheticTestConnector())
    set_connector_registry_override(reg)
    try:
        # Reject permanently blocks subsequent re-approval AND sending.
        rej = client.post(
            f"/api/v1/connectors/messages/{msg_rejected.id}/reject",
            headers=headers,
            json={"comment": "Permanent rejection test."},
        )
        assert rej.status_code == 200

        reapprove = client.post(
            f"/api/v1/connectors/messages/{msg_rejected.id}/approve",
            headers=headers,
            json={"comment": "Attempt to bypass rejection."},
        )
        assert reapprove.status_code == 409

        send_rej = client.post(
            f"/api/v1/connectors/messages/{msg_rejected.id}/send",
            headers=headers,
            json={"connector_id": "synthetic", "recipient": "syn-1"},
        )
        assert send_rej.status_code == 409

        # Once sent, approval state cannot be modified again.
        app_ok = client.post(
            f"/api/v1/connectors/messages/{msg_sent.id}/approve",
            headers=headers,
            json={"comment": "Approve for single send."},
        )
        assert app_ok.status_code == 200

        sent_ok = client.post(
            f"/api/v1/connectors/messages/{msg_sent.id}/send",
            headers=headers,
            json={"connector_id": "synthetic", "recipient": "syn-1"},
        )
        assert sent_ok.status_code == 200

        post_send_reject = client.post(
            f"/api/v1/connectors/messages/{msg_sent.id}/reject",
            headers=headers,
            json={"comment": "Should be blocked after send."},
        )
        assert post_send_reject.status_code == 409
    finally:
        set_connector_registry_override(None)


def test_evidence_tampering_hash_mismatch_detected(
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    senior = make_user(
        email="evidence-hardening@example.org",
        password=TEST_PASSWORD,
        roles=["senior_investigator"],
    )
    case, _, _ = _seed_case_message(db_session, owner_id=senior.id, suffix="130003")
    service = EvidenceService(db_session)
    original_hash = "a" * 64
    tampered_hash = "b" * 64
    ev = service.register_evidence(
        case_id=case.id,
        evidence_type="document",
        file_name="tamper_test.txt",
        storage_location="opaque-key-130003",
        mime_type="text/plain",
        file_size=128,
        sha256_hash=original_hash,
        collected_by=senior.id,
    )
    verification = service.verify_hash(
        evidence_id=ev.id,
        calculated_hash=tampered_hash,
        verified_by=senior.id,
    )
    assert verification.verification_result == "mismatch"
    refreshed = service.get_by_id(ev.id)
    assert refreshed.integrity_status == "mismatch"
