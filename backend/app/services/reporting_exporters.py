"""Open-source PDF (ReportLab), XLSX (OpenPyXL), CSV & ZIP Evidence Bundle exporters."""

from __future__ import annotations

import csv
import io
import json
import uuid
import zipfile
from datetime import UTC, datetime
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.audit_log import AuditLog
from app.models.case import Case
from app.models.control import Approval
from app.models.conversation import Conversation, Message
from app.models.evidence import Evidence
from app.models.intelligence import Indicator, Relationship
from app.models.website import WebsiteExtraction, WebsiteSession
from app.security.file_validation import sanitize_filename
from app.security.hashing import sha256_bytes, sha256_canonical_json
from app.services.fraud_pattern_service import FraudPatternAnalysisService
from app.services.storage import EvidenceStorageBackend

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_spreadsheet_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection (CSV/XLSX)."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in _FORMULA_PREFIXES:
        return f"'{text}"
    return text


def _iso(dt: datetime | None) -> str:
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).isoformat()


def build_case_snapshot(db: Session, case_id: uuid.UUID) -> dict[str, Any]:
    """Aggregate persisted PostgreSQL records for one authorized case."""
    case = db.get(Case, case_id)
    if case is None:
        raise NotFoundError("Case not found.")

    conversations = list(
        db.scalars(
            select(Conversation)
            .where(Conversation.case_id == case_id)
            .order_by(Conversation.created_at.asc())
        ).all()
    )
    conv_ids = [c.id for c in conversations]
    messages = (
        list(
            db.scalars(
                select(Message)
                .where(Message.conversation_id.in_(conv_ids))
                .order_by(Message.sent_at.asc())
            ).all()
        )
        if conv_ids
        else []
    )
    indicators = list(
        db.scalars(
            select(Indicator)
            .where(Indicator.case_id == case_id)
            .order_by(Indicator.created_at.asc())
        ).all()
    )
    relationships = list(
        db.scalars(
            select(Relationship)
            .where(Relationship.case_id == case_id)
            .order_by(Relationship.created_at.asc())
        ).all()
    )
    patterns = FraudPatternAnalysisService(db).analyze_case_patterns(case_id)
    web_sessions = list(
        db.scalars(
            select(WebsiteSession)
            .where(WebsiteSession.case_id == case_id)
            .order_by(WebsiteSession.created_at.asc())
        ).all()
    )
    web_extractions = list(
        db.scalars(
            select(WebsiteExtraction)
            .where(WebsiteExtraction.case_id == case_id)
            .order_by(WebsiteExtraction.extracted_at.asc())
        ).all()
    )
    evidence_items = list(
        db.scalars(
            select(Evidence)
            .where(Evidence.case_id == case_id)
            .order_by(Evidence.collected_at.asc())
        ).all()
    )
    approvals = list(
        db.scalars(
            select(Approval)
            .where(Approval.case_id == case_id)
            .order_by(Approval.requested_at.asc())
        ).all()
    )
    audits = list(
        db.scalars(
            select(AuditLog)
            .where(AuditLog.case_id == case_id)
            .order_by(AuditLog.created_at.asc())
            .limit(500)
        ).all()
    )

    snapshot: dict[str, Any] = {
        "generated_at": _iso(datetime.now(UTC)),
        "case": {
            "id": str(case.id),
            "case_reference": case.case_reference,
            "title": case.title,
            "description": case.description,
            "case_type": case.case_type,
            "priority": case.priority,
            "status": case.status,
            "created_at": _iso(case.created_at),
        },
        "conversations": [
            {
                "id": str(c.id),
                "external_conversation_id": c.external_conversation_id,
                "status": c.conversation_status,
                "started_at": _iso(c.started_at),
            }
            for c in conversations
        ],
        "messages": [
            {
                "id": str(m.id),
                "conversation_id": str(m.conversation_id),
                "external_message_id": m.external_message_id,
                "sender_type": m.sender_type,
                "message_content": m.message_content,
                "sent_at": _iso(m.sent_at),
            }
            for m in messages
        ],
        "indicators": [
            {
                "id": str(i.id),
                "indicator_type": i.indicator_type,
                "display_value": i.display_value,
                "normalized_value": i.normalized_value,
                "classification": i.classification,
                "confidence_score": i.confidence_score,
                "verification_status": i.verification_status,
                "created_at": _iso(i.created_at),
            }
            for i in indicators
        ],
        "correlations": [
            {
                "id": str(r.id),
                "source_indicator_id": str(r.source_indicator_id),
                "target_indicator_id": str(r.target_indicator_id),
                "relationship_type": r.relationship_type,
                "match_type": r.match_type,
                "confidence_score": r.confidence_score,
                "review_status": r.review_status,
                "explanation": r.explanation,
                "created_at": _iso(r.created_at),
            }
            for r in relationships
        ],
        "fraud_patterns": [p.model_dump(mode="json") for p in patterns],
        "website_sessions": [
            {
                "id": str(ws.id),
                "adapter_id": ws.adapter_id,
                "approved_domain": ws.approved_domain,
                "target_url": ws.target_url,
                "status": ws.status,
                "created_at": _iso(ws.created_at),
            }
            for ws in web_sessions
        ],
        "website_extractions": [
            {
                "id": str(w.id),
                "session_id": str(w.session_id),
                "evidence_id": str(w.evidence_id) if w.evidence_id else "",
                "field_name": w.field_name,
                "extracted_value": w.extracted_value,
                "source_url": w.source_url,
                "classification": w.classification,
                "extracted_at": _iso(w.extracted_at),
            }
            for w in web_extractions
        ],
        "evidence": [
            {
                "id": str(e.id),
                "file_name": e.file_name,
                "evidence_type": e.evidence_type,
                "mime_type": e.mime_type,
                "file_size": e.file_size,
                "sha256_hash": e.sha256_hash,
                "integrity_status": e.integrity_status,
                "collected_at": _iso(e.collected_at),
                "_storage_location": e.storage_location,
            }
            for e in evidence_items
        ],
        "reviews": [
            {
                "id": str(a.id),
                "approval_type": a.approval_type,
                "approval_status": a.approval_status,
                "review_comment": a.review_comment or "",
                "reviewed_at": _iso(a.reviewed_at),
            }
            for a in approvals
        ],
        "audit": [
            {
                "id": str(a.id),
                "action": a.action,
                "outcome": a.outcome,
                "resource_type": a.resource_type,
                "resource_id": a.resource_id or "",
                "created_at": _iso(a.created_at),
            }
            for a in audits
        ],
    }
    digest_basis = {
        k: v
        for k, v in snapshot.items()
        if k != "evidence"
    }
    snapshot["snapshot_sha256"] = sha256_canonical_json(digest_basis)
    return snapshot


def _public_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Strip internal physical storage keys before exporting JSON/reports."""
    out = dict(snapshot)
    out["evidence"] = [
        {k: v for k, v in item.items() if not k.startswith("_")}
        for item in snapshot.get("evidence", [])
    ]
    return out


def _draw_header_footer(canvas, doc) -> None:  # type: ignore[no-untyped-def]
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.grey)
    canvas.drawString(48, 760, "CyberTrace AI — CONFIDENTIAL INVESTIGATION REPORT (SYNTHETIC)")
    canvas.drawRightString(564, 30, f"Page {doc.page}")
    canvas.drawString(48, 30, "SHA-256 detects modification; not standalone authenticity proof.")
    canvas.restoreState()


def render_pdf_report(
    snapshot: dict[str, Any],
    *,
    report_title: str,
    report_id: str,
) -> bytes:
    """Render a multi-page professional ReportLab PDF from persisted case snapshot."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        topMargin=56,
        bottomMargin=50,
        leftMargin=48,
        rightMargin=48,
        title=report_title,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "CyberTitle",
        parent=styles["Title"],
        fontSize=22,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=14,
    )
    heading_style = ParagraphStyle(
        "CyberH2",
        parent=styles["Heading2"],
        fontSize=13,
        textColor=colors.HexColor("#0e7490"),
        spaceBefore=12,
        spaceAfter=6,
    )
    body = styles["BodyText"]

    case = snapshot["case"]
    story: list[Any] = [
        Spacer(1, 90),
        Paragraph("CyberTrace AI", title_style),
        Paragraph(report_title, styles["Heading1"]),
        Spacer(1, 18),
        Paragraph(f"<b>Case Reference:</b> {case['case_reference']}", body),
        Paragraph(f"<b>Report ID:</b> {report_id}", body),
        Paragraph(f"<b>Generated (UTC):</b> {snapshot['generated_at']}", body),
        Paragraph(f"<b>Data Snapshot SHA-256:</b> {snapshot['snapshot_sha256']}", body),
        Spacer(1, 14),
        Paragraph(
            "<b>CONFIDENTIALITY NOTICE:</b> Authorized synthetic investigation environment. "
            "AI-generated interpretations require human investigator verification.",
            body,
        ),
        PageBreak(),
        Paragraph("1. Executive Summary & Case Overview", heading_style),
        Paragraph(
            f"<b>Title:</b> {case['title']}<br/>"
            f"<b>Status:</b> {case['status']} | <b>Priority:</b> {case['priority']}<br/>"
            f"<b>Type:</b> {case['case_type']}<br/>"
            f"<b>Description:</b> {case['description'] or 'No description provided.'}",
            body,
        ),
        Spacer(1, 8),
        Paragraph("2. Extracted Indicators", heading_style),
    ]

    ind_rows = [["Type", "Display Value", "Classification", "Verification"]]
    for item in snapshot["indicators"][:100]:
        ind_rows.append(
            [
                item["indicator_type"],
                item["display_value"][:40],
                item["classification"],
                item["verification_status"],
            ]
        )
    if len(ind_rows) == 1:
        ind_rows.append(["(none)", "-", "-", "-"])
    ind_table = Table(ind_rows, repeatRows=1, colWidths=[85, 195, 120, 100])
    ind_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
            ]
        )
    )
    story.append(ind_table)

    story.append(Paragraph("3. Intelligence Correlations", heading_style))
    corr_rows = [["Relationship", "Match Type", "Confidence", "Review Status"]]
    for c in snapshot["correlations"][:100]:
        corr_rows.append(
            [
                c["relationship_type"],
                c["match_type"],
                str(c["confidence_score"]),
                c["review_status"],
            ]
        )
    if len(corr_rows) == 1:
        corr_rows.append(["(none)", "-", "-", "-"])
    corr_table = Table(corr_rows, repeatRows=1, colWidths=[180, 120, 80, 120])
    corr_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
            ]
        )
    )
    story.append(corr_table)

    story.append(Paragraph("4. Evidence Inventory", heading_style))
    ev_rows = [["File Name", "Type", "Integrity", "SHA-256 (prefix)"]]
    for ev in snapshot["evidence"][:100]:
        ev_rows.append(
            [
                ev["file_name"][:36],
                ev["evidence_type"],
                ev["integrity_status"],
                ev["sha256_hash"][:24] + "...",
            ]
        )
    if len(ev_rows) == 1:
        ev_rows.append(["(none)", "-", "-", "-"])
    ev_table = Table(ev_rows, repeatRows=1, colWidths=[180, 100, 90, 130])
    ev_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
            ]
        )
    )
    story.append(ev_table)

    story.extend(
        [
            Paragraph("5. Limitations & Conclusion", heading_style),
            Paragraph(
                "External messaging connectors (Telegram/WhatsApp) and commercial LLM providers "
                "may be unconfigured in local environments. All AI interpretations and pattern "
                "assessments represent investigative leads only and require human verification. "
                "SHA-256 digests detect post-ingestion byte modification but do not independently "
                "establish original source authenticity or legal chain of custody.",
                body,
            ),
        ]
    )

    doc.build(story, onFirstPage=_draw_header_footer, onLaterPages=_draw_header_footer)
    return buf.getvalue()


def render_xlsx_workbook(snapshot: dict[str, Any]) -> bytes:
    """Render an OpenPyXL workbook with 10 structured sheets and formula sanitization."""
    wb = Workbook()
    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    def _populate_sheet(ws, headers: list[str], rows: list[list[Any]]) -> None:  # type: ignore[no-untyped-def]
        ws.append(headers)
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = header_fill
            cell.font = header_font
        for row in rows:
            ws.append([sanitize_spreadsheet_cell(v) for v in row])
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(1, len(rows) + 1)}"
        for col_idx, h in enumerate(headers, start=1):
            ws.column_dimensions[get_column_letter(col_idx)].width = min(48, max(14, len(h) + 6))

    pub = _public_snapshot(snapshot)
    ws_overview = wb.active
    if ws_overview is None:
        ws_overview = wb.create_sheet("Case Overview")
    else:
        ws_overview.title = "Case Overview"
    case = pub["case"]
    _populate_sheet(
        ws_overview,
        ["Field", "Value"],
        [[k, v] for k, v in case.items()] + [["snapshot_sha256", pub["snapshot_sha256"]]],
    )

    _populate_sheet(
        wb.create_sheet("Conversations"),
        ["id", "external_conversation_id", "status", "started_at"],
        [
            [c["id"], c["external_conversation_id"], c["status"], c["started_at"]]
            for c in pub["conversations"]
        ],
    )
    _populate_sheet(
        wb.create_sheet("Messages"),
        [
            "id",
            "conversation_id",
            "external_message_id",
            "sender_type",
            "message_content",
            "sent_at",
        ],
        [
            [
                m["id"],
                m["conversation_id"],
                m["external_message_id"],
                m["sender_type"],
                m["message_content"],
                m["sent_at"],
            ]
            for m in pub["messages"]
        ],
    )
    _populate_sheet(
        wb.create_sheet("Indicators"),
        [
            "id",
            "indicator_type",
            "display_value",
            "classification",
            "confidence_score",
            "verification_status",
            "created_at",
        ],
        [
            [
                i["id"],
                i["indicator_type"],
                i["display_value"],
                i["classification"],
                i["confidence_score"],
                i["verification_status"],
                i["created_at"],
            ]
            for i in pub["indicators"]
        ],
    )
    _populate_sheet(
        wb.create_sheet("Correlations"),
        [
            "id",
            "relationship_type",
            "match_type",
            "confidence_score",
            "review_status",
            "explanation",
        ],
        [
            [
                r["id"],
                r["relationship_type"],
                r["match_type"],
                r["confidence_score"],
                r["review_status"],
                r["explanation"],
            ]
            for r in pub["correlations"]
        ],
    )
    _populate_sheet(
        wb.create_sheet("Fraud Patterns"),
        ["pattern_id", "category", "title", "confidence_assessment", "review_status"],
        [
            [
                p["pattern_id"],
                p["category"],
                p["title"],
                p["confidence_assessment"],
                p["review_status"],
            ]
            for p in pub["fraud_patterns"]
        ],
    )
    _populate_sheet(
        wb.create_sheet("Website Findings"),
        ["id", "session_id", "field_name", "extracted_value", "source_url", "classification"],
        [
            [
                w["id"],
                w["session_id"],
                w["field_name"],
                w["extracted_value"],
                w["source_url"],
                w["classification"],
            ]
            for w in pub["website_extractions"]
        ],
    )
    _populate_sheet(
        wb.create_sheet("Evidence Inventory"),
        ["id", "file_name", "evidence_type", "file_size", "sha256_hash", "integrity_status"],
        [
            [
                e["id"],
                e["file_name"],
                e["evidence_type"],
                e["file_size"],
                e["sha256_hash"],
                e["integrity_status"],
            ]
            for e in pub["evidence"]
        ],
    )
    _populate_sheet(
        wb.create_sheet("Investigator Reviews"),
        ["id", "approval_type", "approval_status", "review_comment", "reviewed_at"],
        [
            [
                a["id"],
                a["approval_type"],
                a["approval_status"],
                a["review_comment"],
                a["reviewed_at"],
            ]
            for a in pub["reviews"]
        ],
    )
    _populate_sheet(
        wb.create_sheet("Audit History"),
        ["id", "action", "outcome", "resource_type", "resource_id", "created_at"],
        [
            [
                a["id"],
                a["action"],
                a["outcome"],
                a["resource_type"],
                a["resource_id"],
                a["created_at"],
            ]
            for a in pub["audit"]
        ],
    )

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def render_csv_export(snapshot: dict[str, Any], section: str) -> bytes:
    """Render UTF-8 CSV for a single case section with formula-injection protection."""
    pub = _public_snapshot(snapshot)
    rows: list[dict[str, Any]] = pub.get(section, [])
    buf = io.StringIO()
    if rows:
        fieldnames = list(rows[0].keys())
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: sanitize_spreadsheet_cell(v) for k, v in row.items()})
    else:
        buf.write("no_records\n")
    return buf.getvalue().encode("utf-8")


def build_evidence_bundle_zip(
    snapshot: dict[str, Any],
    *,
    bundle_id: str,
    storage: EvidenceStorageBackend,
) -> tuple[bytes, dict[str, Any]]:
    """Build a safe ZIP evidence bundle with pre-inclusion SHA-256 verification."""
    pub = _public_snapshot(snapshot)
    pdf_bytes = render_pdf_report(
        snapshot,
        report_title=f"Complete Investigation Report — {pub['case']['case_reference']}",
        report_id=bundle_id,
    )
    manifest_files: list[dict[str, Any]] = []
    zip_buf = io.BytesIO()

    with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        core_artifacts = [
            ("report.pdf", pdf_bytes),
            ("case_summary.json", json.dumps(pub, indent=2).encode("utf-8")),
            ("conversations.csv", render_csv_export(snapshot, "conversations")),
            ("indicators.csv", render_csv_export(snapshot, "indicators")),
            ("correlations.csv", render_csv_export(snapshot, "correlations")),
        ]
        for arcname, data in core_artifacts:
            zf.writestr(arcname, data)
            manifest_files.append(
                {
                    "file_name": arcname,
                    "file_size": len(data),
                    "sha256_hash": sha256_bytes(data),
                    "verification_result": "generated",
                }
            )

        for ev in snapshot["evidence"]:
            safe_name = sanitize_filename(ev["file_name"])
            arcname = f"evidence/{ev['id']}_{safe_name}"
            storage_key = ev.get("_storage_location", "")
            if storage_key and storage.exists(storage_key):
                raw = storage.get_bytes(storage_key)
                calc_hash = sha256_bytes(raw)
                result = "match" if calc_hash == ev["sha256_hash"] else "mismatch"
                zf.writestr(arcname, raw)
                manifest_files.append(
                    {
                        "file_name": arcname,
                        "evidence_id": ev["id"],
                        "file_size": len(raw),
                        "expected_sha256": ev["sha256_hash"],
                        "sha256_hash": calc_hash,
                        "verification_result": result,
                        "collected_at": ev["collected_at"],
                    }
                )
            else:
                manifest_files.append(
                    {
                        "file_name": arcname,
                        "evidence_id": ev["id"],
                        "file_size": 0,
                        "expected_sha256": ev["sha256_hash"],
                        "sha256_hash": "",
                        "verification_result": "unavailable",
                        "collected_at": ev["collected_at"],
                    }
                )

        manifest: dict[str, Any] = {
            "bundle_id": bundle_id,
            "case_id": pub["case"]["id"],
            "generated_at": _iso(datetime.now(UTC)),
            "snapshot_sha256": pub["snapshot_sha256"],
            "notice": (
                "SHA-256 hashes detect post-ingestion modification; they do not independently "
                "prove source authenticity or legal chain of custody."
            ),
            "files": manifest_files,
        }
        zf.writestr("evidence_manifest.json", json.dumps(manifest, indent=2).encode("utf-8"))

    return zip_buf.getvalue(), manifest
