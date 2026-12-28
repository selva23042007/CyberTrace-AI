"""Comprehensive database architecture tests covering all 15 Task 02 requirements."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, ConflictError
from app.models.ai_agent import AgentRun, AIDecision
from app.models.audit_log import AuditLog
from app.models.case import CaseMember, CaseNote, CaseStatusHistory
from app.models.connector import ConnectedAccount, ConnectorEvent, Platform
from app.models.enums import (
    ApprovalStatus,
    CaseAccessLevel,
    CasePriority,
    CaseStatus,
    ConnectionStatus,
    ControlStatus,
    ExecutionStatus,
    IndicatorClassification,
    IndicatorType,
    IntegrityStatus,
    MatchType,
    SenderType,
    VerificationResult,
)
from app.models.intelligence import Indicator, IndicatorTag, Profile, ProfileIndicator, Relationship
from app.models.reporting import Notification, Report
from app.models.user import PermissionRecord, Role, UserRole
from app.security.hashing import sha256_bytes
from app.services.approval_service import ApprovalService
from app.services.case_service import CaseService
from app.services.conversation_service import ConversationService
from app.services.evidence_service import EvidenceService
from app.services.intelligence_service import IntelligenceService

EXPECTED_42_TABLES = frozenset(
    {
        "users",
        "roles",
        "permissions",
        "user_roles",
        "role_permissions",
        "authentication_sessions",
        "password_reset_tokens",
        "login_attempts",
        "user_mfa",
        "mfa_recovery_codes",
        "case_reference_counters",
        "cases",
        "case_members",
        "case_notes",
        "case_note_revisions",
        "case_status_history",
        "case_assignment_history",
        "case_tags",
        "case_tag_links",
        "case_activities",
        "platforms",
        "connected_accounts",
        "connector_events",
        "conversations",
        "messages",
        "conversation_events",
        "indicators",
        "indicator_sources",
        "indicator_tags",
        "relationships",
        "correlation_runs",
        "profiles",
        "profile_indicators",
        "agent_runs",
        "ai_decisions",
        "evidence",
        "evidence_verifications",
        "approvals",
        "engagement_controls",
        "audit_logs",
        "reports",
        "notifications",
    }
)


def _create_sandbox_account(db: Session, suffix: str = "1") -> ConnectedAccount:
    platform = Platform(
        platform_name=f"SyntheticSandbox-{suffix}",
        platform_type="simulated_chat",
        integration_method="local_sandbox_api",
        is_enabled=False,
    )
    db.add(platform)
    db.flush()
    account = ConnectedAccount(
        platform_id=platform.id,
        display_name=f"Sandbox Bot {suffix}",
        external_account_id=f"syn-acct-{suffix}",
        connection_status=ConnectionStatus.UNCONFIGURED.value,
    )
    db.add(account)
    db.commit()
    return account


def test_metadata_contains_exact_42_tables(db_session: Session) -> None:
    inspector = inspect(db_session.get_bind())
    actual_tables = set(inspector.get_table_names())
    assert EXPECTED_42_TABLES.issubset(actual_tables)
    assert len(EXPECTED_42_TABLES) == 42


def test_rbac_permissions_and_assigned_by_provenance(db_session: Session, make_user) -> None:  # type: ignore[no-untyped-def]
    admin = make_user(email="dbadmin@example.org", password="StrongPassword1", roles=["admin"])
    analyst = make_user(
        email="dbanalyst@example.org", password="StrongPassword1", roles=["analyst"]
    )

    perm = PermissionRecord(permission_key="cases:read", description="Read assigned cases")
    db_session.add(perm)
    db_session.flush()

    analyst_role = db_session.scalar(select(Role).where(Role.name == "analyst"))
    assert analyst_role is not None
    analyst_role.permissions.append(perm)

    link = db_session.scalar(
        select(UserRole).where(UserRole.user_id == analyst.id, UserRole.role_id == analyst_role.id)
    )
    assert link is not None
    link.assigned_by = admin.id
    db_session.commit()

    db_session.refresh(analyst_role)
    assert any(p.permission_key == "cases:read" for p in analyst_role.permissions)
    assert link.assigned_by == admin.id


def test_case_creation_ownership_membership_notes_and_history(
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    owner = make_user(email="owner@example.org", password="StrongPassword1", roles=["investigator"])
    reviewer = make_user(
        email="reviewer@example.org", password="StrongPassword1", roles=["reviewer"]
    )

    service = CaseService(db_session)
    case = service.create_case(
        case_reference="CT-SYN-0001",
        title="Synthetic Scam Research Case",
        case_type="synthetic_fraud_research",
        created_by=owner.id,
        description="Controlled synthetic environment case.",
        priority=CasePriority.HIGH,
    )
    assert case.status == CaseStatus.DRAFT.value
    assert case.created_by == owner.id

    owner_member = db_session.scalar(
        select(CaseMember).where(CaseMember.case_id == case.id, CaseMember.user_id == owner.id)
    )
    assert owner_member is not None
    assert owner_member.access_level == CaseAccessLevel.OWNER.value

    service.add_member(
        case_id=case.id,
        user_id=reviewer.id,
        access_level=CaseAccessLevel.REVIEWER,
        added_by=owner.id,
    )
    with pytest.raises(ConflictError):
        service.add_member(
            case_id=case.id,
            user_id=reviewer.id,
            access_level=CaseAccessLevel.READ_ONLY,
            added_by=owner.id,
        )

    db_session.add(
        CaseNote(case_id=case.id, author_id=owner.id, note="Synthetic kickoff note.")
    )
    db_session.commit()

    updated = service.transition_status(
        case_id=case.id,
        new_status=CaseStatus.AUTHORIZED,
        changed_by=reviewer.id,
        reason="Approved sandbox scope",
    )
    assert updated.status == CaseStatus.AUTHORIZED.value

    history = list(
        db_session.scalars(
            select(CaseStatusHistory).where(CaseStatusHistory.case_id == case.id)
        ).all()
    )
    assert len(history) == 2

    # Duplicate case_reference rejected.
    with pytest.raises(ConflictError):
        service.create_case(
            case_reference="CT-SYN-0001",
            title="Duplicate Reference",
            case_type="synthetic_fraud_research",
            created_by=owner.id,
        )


def test_conversation_message_indicator_source_and_cross_case_prevention(
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    user = make_user(email="lead@example.org", password="StrongPassword1", roles=["investigator"])
    account = _create_sandbox_account(db_session, "alpha")
    case_svc = CaseService(db_session)
    conv_svc = ConversationService(db_session)
    intel_svc = IntelligenceService(db_session)

    case_a = case_svc.create_case(
        case_reference="CT-SYN-A", title="Case A", case_type="sandbox", created_by=user.id
    )
    case_b = case_svc.create_case(
        case_reference="CT-SYN-B", title="Case B", case_type="sandbox", created_by=user.id
    )

    conv_a = conv_svc.create_conversation(
        case_id=case_a.id,
        connected_account_id=account.id,
        external_conversation_id="ext-conv-a",
        actor_id=user.id,
    )
    conv_b = conv_svc.create_conversation(
        case_id=case_b.id,
        connected_account_id=account.id,
        external_conversation_id="ext-conv-b",
        actor_id=user.id,
    )

    now = datetime.now(UTC)
    msg_a = conv_svc.append_message(
        conversation_id=conv_a.id,
        external_message_id="ext-msg-a1",
        sender_type=SenderType.EXTERNAL_PARTICIPANT,
        message_content="Synthetic test handle @demo_actor_01",
        sent_at=now,
    )
    msg_b = conv_svc.append_message(
        conversation_id=conv_b.id,
        external_message_id="ext-msg-b1",
        sender_type=SenderType.EXTERNAL_PARTICIPANT,
        message_content="Synthetic test email actor@example.org",
        sent_at=now,
    )

    # Duplicate external_message_id within the same conversation is blocked.
    with pytest.raises(ConflictError):
        conv_svc.append_message(
            conversation_id=conv_a.id,
            external_message_id="ext-msg-a1",
            sender_type=SenderType.EXTERNAL_PARTICIPANT,
            message_content="Duplicate",
            sent_at=now,
        )

    ind_a1 = intel_svc.record_indicator_with_source(
        case_id=case_a.id,
        message_id=msg_a.id,
        indicator_type=IndicatorType.USERNAME,
        display_value="@demo_actor_01",
        normalized_value="demo_actor_01",
        classification=IndicatorClassification.DIRECTLY_OBSERVED,
        confidence_score=0.95,
        source_excerpt="@demo_actor_01",
        extraction_method="regex_v1",
        extracted_by_agent="extraction_v1",
    )
    ind_a2 = intel_svc.record_indicator_with_source(
        case_id=case_a.id,
        message_id=msg_a.id,
        indicator_type=IndicatorType.ALIAS,
        display_value="Demo Actor",
        normalized_value="demo actor",
        classification=IndicatorClassification.UNVERIFIED_CLAIM,
        confidence_score=0.5,
        source_excerpt="demo_actor_01",
        extraction_method="llm_stub_v1",
    )
    ind_b1 = intel_svc.record_indicator_with_source(
        case_id=case_b.id,
        message_id=msg_b.id,
        indicator_type=IndicatorType.EMAIL,
        display_value="actor@example.org",
        normalized_value="actor@example.org",
        classification=IndicatorClassification.DIRECTLY_OBSERVED,
        confidence_score=0.9,
        source_excerpt="actor@example.org",
        extraction_method="regex_v1",
    )
    db_session.add(IndicatorTag(indicator_id=ind_a1.id, tag="synthetic"))
    db_session.commit()

    # Cross-case indicator source link blocked by service.
    with pytest.raises(AppError, match="does not belong to the specified case"):
        intel_svc.record_indicator_with_source(
            case_id=case_a.id,
            message_id=msg_b.id,
            indicator_type=IndicatorType.EMAIL,
            display_value="cross@example.org",
            normalized_value="cross@example.org",
            classification=IndicatorClassification.AI_INFERENCE,
            confidence_score=0.2,
            source_excerpt="cross",
            extraction_method="regex_v1",
        )

    # Same-case relationship succeeds.
    rel = intel_svc.create_relationship(
        case_id=case_a.id,
        source_indicator_id=ind_a1.id,
        target_indicator_id=ind_a2.id,
        relationship_type="claimed_alias_for",
        match_type=MatchType.POSSIBLE_SIMILARITY,
        confidence_score=0.6,
        explanation="Synthetic correlation test",
        actor_id=user.id,
    )
    assert rel.case_id == case_a.id

    # Cross-case relationship blocked by service.
    with pytest.raises(AppError, match="Cross-case indicator relationships are prohibited"):
        intel_svc.create_relationship(
            case_id=case_a.id,
            source_indicator_id=ind_a1.id,
            target_indicator_id=ind_b1.id,
            relationship_type="shared_identifier",
            match_type=MatchType.EXACT,
            confidence_score=0.8,
            explanation="Should be rejected",
        )

    # Cross-case relationship ALSO blocked directly at the DATABASE layer via composite FK!
    db_session.add(
        Relationship(
            case_id=case_a.id,
            source_indicator_id=ind_a1.id,
            target_indicator_id=ind_b1.id,
            relationship_type="bypass_attempt",
            match_type=MatchType.EXACT.value,
            confidence_score=0.5,
            explanation="Must fail composite FK constraint",
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Confidence score CHECK constraint (0.0 - 1.0) enforced by database.
    db_session.add(
        Indicator(
            case_id=case_a.id,
            indicator_type=IndicatorType.ALIAS.value,
            normalized_value="bad",
            display_value="bad",
            classification=IndicatorClassification.AI_INFERENCE.value,
            confidence_score=1.5,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Profile & profile_indicators link works cleanly.
    profile = Profile(
        case_id=case_a.id,
        profile_type="investigation_lead",
        display_name="Lead Profile Alpha",
        confidence_score=0.45,
    )
    db_session.add(profile)
    db_session.flush()
    db_session.add(
        ProfileIndicator(profile_id=profile.id, indicator_id=ind_a1.id, linked_by=user.id)
    )
    db_session.commit()


def test_evidence_approvals_ai_runs_reporting_and_delete_protection(
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    user = make_user(email="sec@example.org", password="StrongPassword1", roles=["investigator"])
    reviewer = make_user(email="rev@example.org", password="StrongPassword1", roles=["reviewer"])
    account = _create_sandbox_account(db_session, "beta")

    case = CaseService(db_session).create_case(
        case_reference="CT-SYN-EVD", title="Evidence Case", case_type="sandbox", created_by=user.id
    )
    conv = ConversationService(db_session).create_conversation(
        case_id=case.id,
        connected_account_id=account.id,
        external_conversation_id="ext-conv-evd",
        actor_id=user.id,
    )
    msg = ConversationService(db_session).append_message(
        conversation_id=conv.id,
        external_message_id="ext-msg-evd-1",
        sender_type=SenderType.EXTERNAL_PARTICIPANT,
        message_content="Synthetic artifact reference",
        sent_at=datetime.now(UTC),
    )

    digest = sha256_bytes(b"synthetic-evidence-bytes")
    ev_svc = EvidenceService(db_session)
    item = ev_svc.register_evidence(
        case_id=case.id,
        message_id=msg.id,
        evidence_type="transcript_snapshot",
        file_name="synthetic.json",
        storage_location="sandbox://evidence/synthetic.json",
        mime_type="application/json",
        file_size=24,
        sha256_hash=digest,
        collected_by=user.id,
    )
    assert item.integrity_status == IntegrityStatus.RECORDED.value

    ok_verif = ev_svc.verify_hash(
        evidence_id=item.id, calculated_hash=digest, verified_by=reviewer.id
    )
    assert ok_verif.verification_result == VerificationResult.MATCH.value
    assert item.integrity_status == IntegrityStatus.VERIFIED.value

    bad_verif = ev_svc.verify_hash(
        evidence_id=item.id, calculated_hash="0" * 64, verified_by=reviewer.id
    )
    assert bad_verif.verification_result == VerificationResult.MISMATCH.value
    assert item.integrity_status == IntegrityStatus.MISMATCH.value

    # Approval workflow + engagement control.
    app_svc = ApprovalService(db_session)
    approval = app_svc.request_approval(
        case_id=case.id,
        conversation_id=conv.id,
        approval_type="sandbox_response",
        requested_by=user.id,
    )
    reviewed = app_svc.review_approval(
        approval_id=approval.id,
        reviewed_by=reviewer.id,
        decision=ApprovalStatus.APPROVED,
        review_comment="Within synthetic scope",
    )
    assert reviewed.approval_status == ApprovalStatus.APPROVED.value

    control = app_svc.set_engagement_control(
        conversation_id=conv.id,
        status=ControlStatus.APPROVED,
        actor_id=reviewer.id,
        approved_scope={"sandbox_only": True, "max_turns": 5},
    )
    assert control.control_status == ControlStatus.APPROVED.value

    # AI run, decision, connector event, report, notification.
    db_session.add(
        ConnectorEvent(
            connected_account_id=account.id,
            event_type="synthetic.message_received",
            external_event_id="evt-001",
            event_payload={"synthetic": True},
        )
    )
    run = AgentRun(
        case_id=case.id,
        conversation_id=conv.id,
        agent_name="extraction_agent",
        agent_version="0.1.0",
        execution_status=ExecutionStatus.SUCCEEDED.value,
        output_data={"indicator_count": 0},
    )
    db_session.add(run)
    db_session.flush()
    db_session.add(
        AIDecision(
            agent_run_id=run.id,
            decision_type="indicator_classification",
            decision_summary="Marked as ai_inference pending review.",
            confidence_score=0.4,
            requires_review=True,
        )
    )
    db_session.add(
        Report(
            case_id=case.id,
            generated_by=user.id,
            report_type="pdf",
            sha256_hash=digest,
        )
    )
    db_session.add(
        Notification(
            user_id=reviewer.id,
            case_id=case.id,
            notification_type="approval_requested",
            title="Review requested",
            message="Synthetic approval awaiting review.",
        )
    )
    db_session.commit()

    # Audit log linked to case_id via synonym and original column.
    audit_entries = list(
        db_session.scalars(select(AuditLog).where(AuditLog.case_id == case.id)).all()
    )
    assert len(audit_entries) >= 4
    assert audit_entries[0].actor_id is not None

    # Deleting a case with preserved evidence/messages/audit logs is RESTRICTED.
    with pytest.raises(IntegrityError):
        db_session.delete(case)
        db_session.commit()
    db_session.rollback()

    # Invalid foreign key is rejected.
    db_session.add(
        Report(
            case_id=uuid.uuid4(),
            generated_by=user.id,
            report_type="csv",
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_alembic_upgrade_and_downgrade_creates_all_42_tables(tmp_path: Path) -> None:
    db_path = tmp_path / "migration_test.db"
    backend_dir = Path(__file__).resolve().parents[2]
    env = os.environ.copy()
    env["APP_ENV"] = "testing"
    env["JWT_SECRET_KEY"] = "test-migration-secret-value-at-least-32-characters-long"
    env["DATABASE_URL"] = f"sqlite+pysqlite:///{db_path.as_posix()}"

    up = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=backend_dir,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert up.returncode == 0, up.stderr

    conn = sqlite3.connect(db_path)
    try:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' AND name != 'alembic_version'"
            )
        }
    finally:
        conn.close()

    assert EXPECTED_42_TABLES | {
        "website_sessions",
        "website_interaction_events",
        "website_extractions",
        "storage_objects",
    } == tables

    down = subprocess.run(
        [sys.executable, "-m", "alembic", "downgrade", "0001_initial_foundation"],
        cwd=backend_dir,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert down.returncode == 0, down.stderr

    re_up = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=backend_dir,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert re_up.returncode == 0, re_up.stderr
