"""PostgreSQL-native integration tests for Task 09: PDF, XLSX, CSV & Evidence Bundles."""

from __future__ import annotations

import io
import json
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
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
    SenderType,
    VerificationStatus,
)
from app.models.intelligence import Indicator
from app.services.reporting_exporters import sanitize_spreadsheet_cell
from app.services.storage import LocalEvidenceStorage, set_evidence_storage_override

TEST_PASSWORD = "CyberTrace#Strong2026!"


def _login_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": TEST_PASSWORD})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _seed_case_with_data(
    db_session: Session, *, owner_id: uuid.UUID, suffix: str = "090001"
) -> Case:
    case = Case(
        case_reference=f"CYB-2026-{suffix}",
        title=f"Reporting Case {suffix}",
        description="Synthetic case for PDF/XLSX/CSV/ZIP bundle verification.",
        case_type="investment_fraud",
        priority=CasePriority.HIGH.value,
        status=CaseStatus.OPEN.value,
        created_by=owner_id,
    )
    db_session.add(case)
    db_session.flush()
    platform = Platform(
        platform_name=f"rep_plat_{suffix}",
        platform_type="sandbox_chat",
        integration_method="synthetic_api",
        is_enabled=True,
    )
    db_session.add(platform)
    db_session.flush()
    acct = ConnectedAccount(
        platform_id=platform.id,
        display_name=f"rep_acct_{suffix}",
        external_account_id=f"rep_ext_{suffix}",
        connection_status=ConnectionStatus.CONNECTED.value,
    )
    db_session.add(acct)
    db_session.flush()
    conv = Conversation(
        case_id=case.id,
        connected_account_id=acct.id,
        external_conversation_id=f"rep_conv_{suffix}",
        conversation_status=ConversationStatus.OPEN.value,
    )
    db_session.add(conv)
    db_session.flush()
    db_session.add(
        Message(
            conversation_id=conv.id,
            external_message_id="rep-msg-1",
            sender_type=SenderType.EXTERNAL_PARTICIPANT.value,
            message_content="=CMD|'/C calc'!A0 guaranteed return test",
            sent_at=datetime(2026, 8, 1, 12, 0, tzinfo=UTC),
        )
    )
    db_session.add(
        Indicator(
            case_id=case.id,
            indicator_type=IndicatorType.EMAIL.value,
            normalized_value="report@example.org",
            display_value="=report@example.org",
            classification=IndicatorClassification.DIRECTLY_OBSERVED.value,
            confidence_score=0.95,
            verification_status=VerificationStatus.UNVERIFIED.value,
            extracted_by_agent="test_seed",
        )
    )
    db_session.commit()
    db_session.refresh(case)
    return case


@pytest.fixture()
def isolated_storage(tmp_path: Path):
    storage = LocalEvidenceStorage(tmp_path / "reports_vault")
    set_evidence_storage_override(storage)
    try:
        yield storage
    finally:
        set_evidence_storage_override(None)


def test_formula_injection_sanitization() -> None:
    assert sanitize_spreadsheet_cell("=SUM(A1:A2)").startswith("'")
    assert sanitize_spreadsheet_cell("+123456").startswith("'")
    assert sanitize_spreadsheet_cell("-1+1").startswith("'")
    assert sanitize_spreadsheet_cell("@alert").startswith("'")
    assert sanitize_spreadsheet_cell("normal text") == "normal text"


def test_pdf_xlsx_csv_evidence_bundle_verify_and_security(
    client: TestClient,
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
    isolated_storage,  # type: ignore[no-untyped-def]
) -> None:
    senior = make_user(
        email="senior-rep@example.org",
        password=TEST_PASSWORD,
        roles=["senior_investigator"],
    )
    other = make_user(
        email="other-rep@example.org",
        password=TEST_PASSWORD,
        roles=["investigator"],
    )
    case = _seed_case_with_data(db_session, owner_id=senior.id, suffix="090001")
    headers = _login_headers(client, senior.email)
    headers_other = _login_headers(client, other.email)

    # Upload a synthetic evidence file so it lands inside the ZIP bundle.
    ev_resp = client.post(
        f"/api/v1/cases/{case.id}/evidence",
        headers=headers,
        files={"file": ("note.txt", b"synthetic evidence bytes", "text/plain")},
    )
    assert ev_resp.status_code == 201

    # 1. PDF report create -> generate -> download -> verify -> history.
    cr_pdf = client.post(
        f"/api/v1/cases/{case.id}/reports",
        headers=headers,
        json={"report_type": "pdf"},
    )
    assert cr_pdf.status_code == 201, cr_pdf.text
    pdf_id = cr_pdf.json()["data"]["id"]

    gen_pdf = client.post(f"/api/v1/reports/{pdf_id}/generate", headers=headers)
    assert gen_pdf.status_code == 200, gen_pdf.text
    assert gen_pdf.json()["data"]["report_status"] == "ready"
    assert len(gen_pdf.json()["data"]["sha256_hash"]) == 64

    dl_pdf = client.get(f"/api/v1/reports/{pdf_id}/download", headers=headers)
    assert dl_pdf.status_code == 200
    assert dl_pdf.content.startswith(b"%PDF-")

    ver_pdf = client.post(f"/api/v1/reports/{pdf_id}/verify", headers=headers)
    assert ver_pdf.status_code == 200
    assert ver_pdf.json()["data"]["verified"] is True

    hist_pdf = client.get(f"/api/v1/reports/{pdf_id}/history", headers=headers)
    assert hist_pdf.status_code == 200
    assert len(hist_pdf.json()["data"]) >= 3

    # Cross-case investigator denied (non-disclosing 404).
    dl_other = client.get(f"/api/v1/reports/{pdf_id}/download", headers=headers_other)
    assert dl_other.status_code == 404

    # 2. XLSX report with 10 sheets & formula injection neutralized.
    cr_xlsx = client.post(
        f"/api/v1/cases/{case.id}/reports",
        headers=headers,
        json={"report_type": "xlsx"},
    )
    xlsx_id = cr_xlsx.json()["data"]["id"]
    assert client.post(f"/api/v1/reports/{xlsx_id}/generate", headers=headers).status_code == 200
    dl_xlsx = client.get(f"/api/v1/reports/{xlsx_id}/download", headers=headers)
    assert dl_xlsx.status_code == 200
    wb = load_workbook(io.BytesIO(dl_xlsx.content))
    assert wb.sheetnames == [
        "Case Overview",
        "Conversations",
        "Messages",
        "Indicators",
        "Correlations",
        "Fraud Patterns",
        "Website Findings",
        "Evidence Inventory",
        "Investigator Reviews",
        "Audit History",
    ]
    msg_cell = wb["Messages"].cell(row=2, column=5).value
    assert str(msg_cell).startswith("'=CMD")

    # 3. CSV export with formula injection neutralized.
    cr_csv = client.post(
        f"/api/v1/cases/{case.id}/reports",
        headers=headers,
        json={"report_type": "csv_indicators"},
    )
    csv_id = cr_csv.json()["data"]["id"]
    assert client.post(f"/api/v1/reports/{csv_id}/generate", headers=headers).status_code == 200
    dl_csv = client.get(f"/api/v1/reports/{csv_id}/download", headers=headers)
    assert dl_csv.status_code == 200
    csv_text = dl_csv.content.decode("utf-8")
    assert "'=report@example.org" in csv_text

    # 4. ZIP Evidence Bundle with valid manifest & SHA-256 verification.
    bundle_resp = client.post(f"/api/v1/cases/{case.id}/evidence-bundles", headers=headers)
    assert bundle_resp.status_code == 201, bundle_resp.text
    bundle_id = bundle_resp.json()["data"]["id"]

    dl_bundle = client.get(f"/api/v1/evidence-bundles/{bundle_id}/download", headers=headers)
    assert dl_bundle.status_code == 200
    with zipfile.ZipFile(io.BytesIO(dl_bundle.content)) as zf:
        names = set(zf.namelist())
        assert {
            "report.pdf",
            "case_summary.json",
            "conversations.csv",
            "indicators.csv",
            "correlations.csv",
            "evidence_manifest.json",
        }.issubset(names)
        assert not any(".." in n or n.startswith("/") for n in names)
        manifest = json.loads(zf.read("evidence_manifest.json").decode("utf-8"))
        assert manifest["bundle_id"] == bundle_id
        assert any(f.get("verification_result") == "match" for f in manifest["files"])

    # Unauthorized cross-case bundle download rejected.
    b_other = client.get(f"/api/v1/evidence-bundles/{bundle_id}/download", headers=headers_other)
    assert b_other.status_code in {403, 404}

    # Audit events created.
    actions = {
        a.action
        for a in db_session.scalars(select(AuditLog).where(AuditLog.case_id == case.id)).all()
    }
    assert {
        "reports.create",
        "reports.generate",
        "reports.download",
        "reports.verify",
        "evidence_bundles.generate",
    }.issubset(actions)
