"""PostgreSQL-native integration tests for Task 06: Intelligence Graph, Correlation & Patterns."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.case import Case
from app.models.connector import ConnectedAccount, Platform
from app.models.conversation import Conversation, Message
from app.models.enums import (
    CasePriority,
    CaseStatus,
    ConnectionStatus,
    ConversationStatus,
    IndicatorClassification,
    IndicatorType,
    MatchType,
    ReviewStatus,
    SenderType,
    VerificationStatus,
)
from app.models.intelligence import Indicator, IndicatorSource, Profile, ProfileIndicator

TEST_PASSWORD = "CyberTrace#Strong2026!"


def _login_headers(client: TestClient, email: str, password: str = TEST_PASSWORD) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _seed_cross_conv_case(db_session: Session, *, owner_id: uuid.UUID, suffix: str = "060001"):
    case = Case(
        case_reference=f"CYB-2026-{suffix}",
        title=f"Cross-Conv Intel Case {suffix}",
        description="Synthetic cross-conversation correlation case.",
        case_type="investment_fraud",
        priority=CasePriority.HIGH.value,
        status=CaseStatus.OPEN.value,
        created_by=owner_id,
    )
    db_session.add(case)
    db_session.flush()

    platform = Platform(
        platform_name=f"Intel Sandbox {suffix}",
        platform_type="sandbox_chat",
        integration_method="synthetic_api",
        is_enabled=True,
    )
    db_session.add(platform)
    db_session.flush()

    account = ConnectedAccount(
        platform_id=platform.id,
        display_name=f"Intel Handle {suffix}",
        external_account_id=f"intel-acct-{suffix}-{uuid.uuid4().hex[:6]}",
        connection_status=ConnectionStatus.CONNECTED.value,
    )
    db_session.add(account)
    db_session.flush()

    c1 = Conversation(
        case_id=case.id,
        connected_account_id=account.id,
        external_conversation_id=f"intel-conv-a-{suffix}",
        conversation_status=ConversationStatus.OPEN.value,
    )
    c2 = Conversation(
        case_id=case.id,
        connected_account_id=account.id,
        external_conversation_id=f"intel-conv-b-{suffix}",
        conversation_status=ConversationStatus.OPEN.value,
    )
    db_session.add_all([c1, c2])
    db_session.flush()

    t0 = datetime(2026, 7, 1, 9, 0, tzinfo=UTC)
    m1 = Message(
        conversation_id=c1.id,
        external_message_id="m1",
        sender_type=SenderType.EXTERNAL_PARTICIPANT.value,
        message_content="Guaranteed return investment! Email shared@example.org, call 9876543210.",
        sent_at=t0,
    )
    m2 = Message(
        conversation_id=c2.id,
        external_message_id="m2",
        sender_type=SenderType.EXTERNAL_PARTICIPANT.value,
        message_content="Job offer with registration fee! Contact shared@example.org.",
        sent_at=t0 + timedelta(minutes=10),
    )
    db_session.add_all([m1, m2])
    db_session.flush()

    ind_email_1 = Indicator(
        case_id=case.id,
        indicator_type=IndicatorType.EMAIL.value,
        normalized_value="shared@example.org",
        display_value="shared@example.org",
        classification=IndicatorClassification.DIRECTLY_OBSERVED.value,
        confidence_score=0.95,
        verification_status=VerificationStatus.UNVERIFIED.value,
        extracted_by_agent="test_seed",
    )
    ind_email_2 = Indicator(
        case_id=case.id,
        indicator_type=IndicatorType.EMAIL.value,
        normalized_value="shared@example.org",
        display_value="SHARED@example.org",
        classification=IndicatorClassification.DIRECTLY_OBSERVED.value,
        confidence_score=0.95,
        verification_status=VerificationStatus.UNVERIFIED.value,
        extracted_by_agent="test_seed",
    )
    ind_name_1 = Indicator(
        case_id=case.id,
        indicator_type=IndicatorType.NAME.value,
        normalized_value="arjun mehta",
        display_value="Arjun Mehta",
        classification=IndicatorClassification.UNVERIFIED_CLAIM.value,
        confidence_score=0.70,
        verification_status=VerificationStatus.UNVERIFIED.value,
        extracted_by_agent="test_seed",
    )
    ind_name_2 = Indicator(
        case_id=case.id,
        indicator_type=IndicatorType.NAME.value,
        normalized_value="deepak sharma",
        display_value="Deepak Sharma",
        classification=IndicatorClassification.UNVERIFIED_CLAIM.value,
        confidence_score=0.70,
        verification_status=VerificationStatus.UNVERIFIED.value,
        extracted_by_agent="test_seed",
    )
    db_session.add_all([ind_email_1, ind_email_2, ind_name_1, ind_name_2])
    db_session.flush()

    db_session.add_all(
        [
            IndicatorSource(
                indicator_id=ind_email_1.id,
                message_id=m1.id,
                source_excerpt="shared@example.org",
                extraction_method="seed",
            ),
            IndicatorSource(
                indicator_id=ind_email_2.id,
                message_id=m2.id,
                source_excerpt="shared@example.org",
                extraction_method="seed",
            ),
            IndicatorSource(
                indicator_id=ind_name_1.id,
                message_id=m1.id,
                source_excerpt="Arjun Mehta",
                extraction_method="seed",
            ),
            IndicatorSource(
                indicator_id=ind_name_2.id,
                message_id=m2.id,
                source_excerpt="Deepak Sharma",
                extraction_method="seed",
            ),
        ]
    )

    profile = Profile(
        case_id=case.id,
        profile_type="investigation_lead",
        display_name="Lead A",
        summary="Synthetic investigation lead.",
        confidence_score=0.5,
        verification_status=VerificationStatus.UNVERIFIED.value,
    )
    db_session.add(profile)
    db_session.flush()
    db_session.add(
        ProfileIndicator(
            profile_id=profile.id,
            indicator_id=ind_email_1.id,
            association_status=ReviewStatus.PENDING_REVIEW.value,
        )
    )
    db_session.commit()
    return case, ind_email_1


def test_graph_correlation_patterns_and_human_review_flow(
    client: TestClient,
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    senior = make_user(
        email="senior-graph@example.org",
        password=TEST_PASSWORD,
        roles=["senior_investigator"],
    )
    other = make_user(
        email="other-graph@example.org",
        password=TEST_PASSWORD,
        roles=["investigator"],
    )
    case, ind_email_1 = _seed_cross_conv_case(db_session, owner_id=senior.id, suffix="060001")
    headers = _login_headers(client, senior.email)
    headers_other = _login_headers(client, other.email)

    # Trigger cross-conversation correlation.
    corr_resp = client.post(f"/api/v1/intelligence/cases/{case.id}/correlate", headers=headers)
    assert corr_resp.status_code == 200, corr_resp.text
    corr_data = corr_resp.json()["data"]
    assert corr_data["exact_matches"] >= 1
    assert corr_data["contradictions_detected"] >= 1
    assert corr_data["relationships_persisted"] >= 2

    # Build graph and verify nodes/edges are unique and provenance-linked.
    graph_resp = client.get(f"/api/v1/intelligence/cases/{case.id}/graph", headers=headers)
    assert graph_resp.status_code == 200, graph_resp.text
    graph = graph_resp.json()["data"]
    node_ids = [n["id"] for n in graph["nodes"]]
    edge_ids = [e["id"] for e in graph["edges"]]
    assert len(node_ids) == len(set(node_ids))
    assert len(edge_ids) == len(set(edge_ids))
    assert graph["summary"]["conversations_count"] == 2
    assert graph["summary"]["exact_matches"] >= 1
    assert graph["summary"]["contradictions_count"] >= 1

    # Nodes & edges paginated endpoints.
    nodes_resp = client.get(
        f"/api/v1/intelligence/cases/{case.id}/nodes?node_type=indicator",
        headers=headers,
    )
    assert nodes_resp.status_code == 200
    assert nodes_resp.json()["data"]["pagination"]["total"] == 4

    edges_resp = client.get(
        f"/api/v1/intelligence/cases/{case.id}/edges?page=1&page_size=20",
        headers=headers,
    )
    assert edges_resp.status_code == 200
    assert edges_resp.json()["data"]["pagination"]["total"] >= 1

    # Indicator sources endpoint.
    src_resp = client.get(
        f"/api/v1/intelligence/indicators/{ind_email_1.id}/sources",
        headers=headers,
    )
    assert src_resp.status_code == 200
    assert len(src_resp.json()["data"]) == 1

    # Correlations list & relationship detail + review.
    list_corr = client.get(
        f"/api/v1/intelligence/cases/{case.id}/correlations",
        headers=headers,
    )
    assert list_corr.status_code == 200
    rels = list_corr.json()["data"]["items"]
    assert any(r["match_type"] == MatchType.NORMALIZED_EXACT.value for r in rels)
    assert any(r["match_type"] == MatchType.CONTRADICTORY.value for r in rels)
    assert all(r["review_status"] == ReviewStatus.PENDING_REVIEW.value for r in rels)

    rel_id = rels[0]["id"]
    detail_resp = client.get(f"/api/v1/intelligence/relationships/{rel_id}", headers=headers)
    assert detail_resp.status_code == 200
    assert len(detail_resp.json()["data"]["supporting_sources"]) >= 1

    rev_resp = client.post(
        f"/api/v1/intelligence/relationships/{rel_id}/review",
        headers=headers,
        json={"decision": "approved", "comment": "Corroborated across two sandbox threads."},
    )
    assert rev_resp.status_code == 200
    assert rev_resp.json()["data"]["review_status"] == ReviewStatus.APPROVED.value

    # Fraud patterns detected across both categories + human review.
    pat_resp = client.get(f"/api/v1/intelligence/cases/{case.id}/patterns", headers=headers)
    assert pat_resp.status_code == 200
    patterns = pat_resp.json()["data"]
    cats = {p["category"] for p in patterns}
    assert {"investment_trading_fraud", "employment_recruitment_fraud"}.issubset(cats)

    pat_id = patterns[0]["pattern_id"]
    pat_rev = client.post(
        f"/api/v1/intelligence/patterns/{pat_id}/review",
        headers=headers,
        json={"case_id": str(case.id), "decision": "approved", "comment": "Valid indicator."},
    )
    assert pat_rev.status_code == 200
    assert pat_rev.json()["data"]["approval_status"] == "approved"

    # Cross-case isolation: unrelated investigator gets non-disclosing 404.
    graph_other = client.get(
        f"/api/v1/intelligence/cases/{case.id}/graph", headers=headers_other
    )
    assert graph_other.status_code == 404
    corr_other = client.post(
        f"/api/v1/intelligence/cases/{case.id}/correlate", headers=headers_other
    )
    assert corr_other.status_code == 404
    rel_other = client.get(
        f"/api/v1/intelligence/relationships/{rel_id}", headers=headers_other
    )
    assert rel_other.status_code == 404

    # Audit log records persisted.
    actions = {
        a.action
        for a in db_session.scalars(select(AuditLog).where(AuditLog.case_id == case.id)).all()
    }
    assert {
        "intelligence.correlate",
        "ai.relationship.review",
        "intelligence.pattern.review",
    }.issubset(actions)
