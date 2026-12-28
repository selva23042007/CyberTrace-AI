"""PostgreSQL-native integration tests for Task 07: Telegram + Synthetic Connectors."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.registry import ConnectorRegistry, set_connector_registry_override
from app.connectors.schemas import ConnectorState
from app.connectors.synthetic import SyntheticTestConnector
from app.connectors.telegram import TelegramBotConnector
from app.models.audit_log import AuditLog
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

TEST_PASSWORD = "CyberTrace#Strong2026!"
TG_SECRET = "tg-webhook-secret-test-123"


def _login_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": TEST_PASSWORD})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _seed_conv_message(
    db_session: Session,
    *,
    owner_id: uuid.UUID,
    suffix: str = "070001",
    conv_status: ConversationStatus = ConversationStatus.OPEN,
) -> tuple[Case, Conversation, Message]:
    case = Case(
        case_reference=f"CYB-2026-{suffix}",
        title=f"Connector Case {suffix}",
        description="Synthetic connector test case.",
        case_type="other",
        priority=CasePriority.MEDIUM.value,
        status=CaseStatus.OPEN.value,
        created_by=owner_id,
    )
    db_session.add(case)
    db_session.flush()
    platform = Platform(
        platform_name=f"test_plat_{suffix}",
        platform_type="sandbox_chat",
        integration_method="webhook_api",
        is_enabled=True,
    )
    db_session.add(platform)
    db_session.flush()
    acct = ConnectedAccount(
        platform_id=platform.id,
        display_name=f"acct_{suffix}",
        external_account_id=f"ext_{suffix}",
        connection_status=ConnectionStatus.CONNECTED.value,
    )
    db_session.add(acct)
    db_session.flush()
    conv = Conversation(
        case_id=case.id,
        connected_account_id=acct.id,
        external_conversation_id=f"conv_{suffix}",
        conversation_status=conv_status.value,
    )
    db_session.add(conv)
    db_session.flush()
    msg = Message(
        conversation_id=conv.id,
        external_message_id=f"msg_{suffix}",
        sender_type=SenderType.SANDBOX_AGENT.value,
        message_content="Synthetic suggested follow-up message.",
        sent_at=datetime.now(UTC),
    )
    db_session.add(msg)
    db_session.commit()
    db_session.refresh(case)
    db_session.refresh(conv)
    db_session.refresh(msg)
    return case, conv, msg


@pytest.fixture()
def mocked_registry():
    async def tg_transport(method: str, api_method: str, payload):  # type: ignore[no-untyped-def]
        if api_method == "getMe":
            return {"ok": True, "result": {"username": "cybertrace_test_bot"}}
        if api_method == "sendMessage":
            return {"ok": True, "result": {"message_id": 777}}
        return {"ok": False}

    reg = ConnectorRegistry()
    reg.register(SyntheticTestConnector())
    reg.register(
        TelegramBotConnector(
            bot_token="123456:MOCKED_TOKEN_NOT_REAL",
            webhook_secret=TG_SECRET,
            allowed_chat_ids="999001",
            transport=tg_transport,
        )
    )
    set_connector_registry_override(reg)
    try:
        yield reg
    finally:
        set_connector_registry_override(None)


def test_connector_registry_telegram_webhook_and_dedup(
    client: TestClient,
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
    mocked_registry,  # type: ignore[no-untyped-def]
) -> None:
    admin = make_user(email="admin-conn@example.org", password=TEST_PASSWORD, roles=["admin"])
    headers = _login_headers(client, admin.email)

    list_resp = client.get("/api/v1/connectors", headers=headers)
    assert list_resp.status_code == 200
    assert "MOCKED_TOKEN_NOT_REAL" not in list_resp.text
    assert TG_SECRET not in list_resp.text
    ids = {c["connector_id"] for c in list_resp.json()["data"]}
    assert ids == {"synthetic", "telegram"}

    syn_conn = client.post("/api/v1/connectors/synthetic/connect", headers=headers)
    assert syn_conn.status_code == 200
    assert syn_conn.json()["data"]["state"] == ConnectorState.CONNECTED.value

    bad_tg = client.post(
        "/api/v1/connectors/telegram/webhook",
        json={
            "update_id": 1001,
            "message": {"message_id": 1, "chat": {"id": 999001}, "text": "hi"},
        },
        headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"},
    )
    assert bad_tg.status_code == 403

    tg_payload = {
        "update_id": 1001,
        "message": {
            "message_id": 10,
            "date": 1750000000,
            "chat": {"id": 999001},
            "from": {"id": 42},
            "text": "Synthetic telegram ping",
        },
    }
    ok_tg = client.post(
        "/api/v1/connectors/telegram/webhook",
        json=tg_payload,
        headers={"X-Telegram-Bot-Api-Secret-Token": TG_SECRET},
    )
    assert ok_tg.status_code == 200
    assert ok_tg.json()["data"]["duplicate"] is False
    assert ok_tg.json()["data"]["normalized_count"] == 1

    dup_tg = client.post(
        "/api/v1/connectors/telegram/webhook",
        json=tg_payload,
        headers={"X-Telegram-Bot-Api-Secret-Token": TG_SECRET},
    )
    assert dup_tg.status_code == 200
    assert dup_tg.json()["data"]["duplicate"] is True

    ev_resp = client.get("/api/v1/connectors/telegram/events", headers=headers)
    assert ev_resp.status_code == 200
    assert ev_resp.json()["data"]["pagination"]["total"] == 1


def test_outbound_approval_gate_stopped_conversation_and_audit(
    client: TestClient,
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
    mocked_registry,  # type: ignore[no-untyped-def]
) -> None:
    senior = make_user(
        email="senior-conn@example.org",
        password=TEST_PASSWORD,
        roles=["senior_investigator"],
    )
    other = make_user(
        email="other-conn@example.org",
        password=TEST_PASSWORD,
        roles=["investigator"],
    )
    case, _, msg = _seed_conv_message(db_session, owner_id=senior.id, suffix="070001")
    _, _, stopped_msg = _seed_conv_message(
        db_session,
        owner_id=senior.id,
        suffix="070002",
        conv_status=ConversationStatus.CLOSED,
    )
    headers = _login_headers(client, senior.email)
    headers_other = _login_headers(client, other.email)

    unapproved = client.post(
        f"/api/v1/connectors/messages/{msg.id}/send",
        headers=headers,
        json={"connector_id": "synthetic", "recipient": "syn-user-1"},
    )
    assert unapproved.status_code == 409

    cross = client.post(
        f"/api/v1/connectors/messages/{msg.id}/approve",
        headers=headers_other,
        json={"comment": "unauthorized"},
    )
    assert cross.status_code in {403, 404}

    stop_app = client.post(
        f"/api/v1/connectors/messages/{stopped_msg.id}/approve",
        headers=headers,
        json={"comment": "should fail"},
    )
    assert stop_app.status_code == 409

    app_resp = client.post(
        f"/api/v1/connectors/messages/{msg.id}/approve",
        headers=headers,
        json={"comment": "Approved for synthetic sandbox delivery."},
    )
    assert app_resp.status_code == 200
    assert app_resp.json()["data"]["status"] == "approved"

    send_resp = client.post(
        f"/api/v1/connectors/messages/{msg.id}/send",
        headers=headers,
        json={"connector_id": "synthetic", "recipient": "syn-user-1"},
    )
    assert send_resp.status_code == 200
    assert send_resp.json()["data"]["state"] == "sent"
    assert send_resp.json()["data"]["simulated"] is True

    actions = {
        a.action
        for a in db_session.scalars(select(AuditLog).where(AuditLog.case_id == case.id)).all()
    }
    assert {"connectors.message.approved", "connectors.message.send"}.issubset(actions)


def test_outbound_queue_reject_block_and_duplicate_send_prevention(
    client: TestClient,
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
    mocked_registry,  # type: ignore[no-untyped-def]
) -> None:
    senior = make_user(
        email="senior-queue@example.org",
        password=TEST_PASSWORD,
        roles=["senior_investigator"],
    )
    other = make_user(
        email="other-queue@example.org",
        password=TEST_PASSWORD,
        roles=["investigator"],
    )
    _, conv_a, msg_approve = _seed_conv_message(db_session, owner_id=senior.id, suffix="070101")
    _, _, msg_reject = _seed_conv_message(db_session, owner_id=senior.id, suffix="070102")
    # Seed an incoming message before msg_approve for context verification.
    incoming = Message(
        conversation_id=conv_a.id,
        external_message_id="in_070101",
        sender_type=SenderType.EXTERNAL_PARTICIPANT.value,
        sender_external_id="***3127",
        message_content="Incoming synthetic inquiry",
        sent_at=datetime.now(UTC),
    )
    db_session.add(incoming)
    msg_approve.sent_at = datetime.now(UTC)
    db_session.commit()

    headers = _login_headers(client, senior.email)
    headers_other = _login_headers(client, other.email)

    # Authorized owner sees both pending messages.
    q_owner = client.get("/api/v1/connectors/outbound-queue", headers=headers)
    assert q_owner.status_code == 200
    data_owner = q_owner.json()["data"]
    assert data_owner["counts"]["pending"] == 2
    ids_owner = {item["message_id"] for item in data_owner["items"]}
    assert {str(msg_approve.id), str(msg_reject.id)}.issubset(ids_owner)

    # Another investigator without case access cannot see those queued replies.
    q_other = client.get("/api/v1/connectors/outbound-queue", headers=headers_other)
    assert q_other.status_code == 200
    ids_other = {item["message_id"] for item in q_other.json()["data"]["items"]}
    assert str(msg_approve.id) not in ids_other
    assert str(msg_reject.id) not in ids_other

    # Rejecting a message blocks sending with 409.
    rej = client.post(
        f"/api/v1/connectors/messages/{msg_reject.id}/reject",
        headers=headers,
        json={"comment": "Rejected during QA verification."},
    )
    assert rej.status_code == 200
    assert rej.json()["data"]["status"] == "rejected"

    send_rejected = client.post(
        f"/api/v1/connectors/messages/{msg_reject.id}/send",
        headers=headers,
        json={"connector_id": "synthetic", "recipient": "syn-user-1"},
    )
    assert send_rejected.status_code == 409

    # Approve and send once -> succeeds; second send -> 409 duplicate prevented.
    app_ok = client.post(
        f"/api/v1/connectors/messages/{msg_approve.id}/approve",
        headers=headers,
        json={"comment": "Approved for single synthetic send."},
    )
    assert app_ok.status_code == 200

    first_send = client.post(
        f"/api/v1/connectors/messages/{msg_approve.id}/send",
        headers=headers,
        json={"connector_id": "synthetic", "recipient": "syn-user-1"},
    )
    assert first_send.status_code == 200
    assert first_send.json()["data"]["state"] == "sent"

    dup_send = client.post(
        f"/api/v1/connectors/messages/{msg_approve.id}/send",
        headers=headers,
        json={"connector_id": "synthetic", "recipient": "syn-user-1"},
    )
    assert dup_send.status_code == 409

    # Final queue counts reflect 1 sent and 1 rejected.
    q_final = client.get("/api/v1/connectors/outbound-queue", headers=headers)
    assert q_final.status_code == 200
    counts = q_final.json()["data"]["counts"]
    assert counts["sent"] == 1
    assert counts["rejected"] == 1
    assert counts["pending"] == 0
