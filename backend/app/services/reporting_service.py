"""Enterprise reporting, versioning, evidence bundling & integrity verification service."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models.audit_log import AuditLog
from app.models.case import Case
from app.models.enums import ReportStatus
from app.models.reporting import Report
from app.security.hashing import sha256_bytes, verify_sha256_digest
from app.services.audit_service import AuditService
from app.services.reporting_exporters import (
    build_case_snapshot,
    build_evidence_bundle_zip,
    render_csv_export,
    render_pdf_report,
    render_xlsx_workbook,
)
from app.services.storage import get_evidence_storage

_MIME_BY_TYPE: dict[str, tuple[str, str]] = {
    "pdf": ("application/pdf", "pdf"),
    "complete_pdf": ("application/pdf", "pdf"),
    "xlsx": (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "xlsx",
    ),
    "csv_indicators": ("text/csv; charset=utf-8", "csv"),
    "csv_conversations": ("text/csv; charset=utf-8", "csv"),
    "csv_messages": ("text/csv; charset=utf-8", "csv"),
    "csv_correlations": ("text/csv; charset=utf-8", "csv"),
    "csv_evidence": ("text/csv; charset=utf-8", "csv"),
    "csv_audit": ("text/csv; charset=utf-8", "csv"),
    "evidence_bundle": ("application/zip", "zip"),
}


class ReportingService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._audit = AuditService(db)

    def create_report(
        self,
        *,
        case_id: uuid.UUID,
        report_type: str,
        actor_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> Report:
        if self._db.get(Case, case_id) is None:
            raise NotFoundError("Case not found.")
        normalized_type = report_type.strip().lower()
        if normalized_type not in _MIME_BY_TYPE:
            raise ConflictError(f"Unsupported report type '{report_type}'.")

        report = Report(
            case_id=case_id,
            generated_by=actor_id,
            report_type=normalized_type,
            report_status=ReportStatus.QUEUED.value,
        )
        self._db.add(report)
        self._db.flush()
        self._audit.record(
            action="reports.create",
            actor_user_id=actor_id,
            case_id=case_id,
            resource_type="report",
            resource_id=str(report.id),
            ip_address=ip_address,
            metadata={"report_type": normalized_type},
        )
        self._db.commit()
        self._db.refresh(report)
        return report

    def generate_report(
        self,
        *,
        report: Report,
        actor_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> Report:
        snapshot = build_case_snapshot(self._db, report.case_id)
        rtype = report.report_type
        if rtype in {"pdf", "complete_pdf"}:
            data = render_pdf_report(
                snapshot,
                report_title=f"Investigation Report — {snapshot['case']['case_reference']}",
                report_id=str(report.id),
            )
        elif rtype == "xlsx":
            data = render_xlsx_workbook(snapshot)
        elif rtype.startswith("csv_"):
            section = rtype.removeprefix("csv_")
            data = render_csv_export(snapshot, section)
        elif rtype == "evidence_bundle":
            data, _ = build_evidence_bundle_zip(
                snapshot,
                bundle_id=str(report.id),
                storage=get_evidence_storage(),
            )
        else:
            raise ConflictError(f"Unsupported report type '{rtype}'.")

        storage = get_evidence_storage()
        storage_key = storage.put_bytes(data)
        digest = sha256_bytes(data)

        report.storage_location = storage_key
        report.sha256_hash = digest
        report.report_status = ReportStatus.READY.value

        self._audit.record(
            action="reports.generate",
            actor_user_id=actor_id,
            case_id=report.case_id,
            resource_type="report",
            resource_id=str(report.id),
            ip_address=ip_address,
            metadata={
                "report_type": rtype,
                "sha256_hash": digest,
                "snapshot_sha256": snapshot["snapshot_sha256"],
                "byte_size": len(data),
            },
        )
        self._db.commit()
        self._db.refresh(report)
        return report

    def create_and_generate_bundle(
        self,
        *,
        case_id: uuid.UUID,
        actor_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> tuple[Report, dict[str, Any]]:
        if self._db.get(Case, case_id) is None:
            raise NotFoundError("Case not found.")
        report = Report(
            case_id=case_id,
            generated_by=actor_id,
            report_type="evidence_bundle",
            report_status=ReportStatus.GENERATING.value,
        )
        self._db.add(report)
        self._db.flush()

        snapshot = build_case_snapshot(self._db, case_id)
        zip_bytes, manifest = build_evidence_bundle_zip(
            snapshot,
            bundle_id=str(report.id),
            storage=get_evidence_storage(),
        )
        storage_key = get_evidence_storage().put_bytes(zip_bytes)
        digest = sha256_bytes(zip_bytes)

        report.storage_location = storage_key
        report.sha256_hash = digest
        report.report_status = ReportStatus.READY.value

        self._audit.record(
            action="evidence_bundles.generate",
            actor_user_id=actor_id,
            case_id=case_id,
            resource_type="evidence_bundle",
            resource_id=str(report.id),
            ip_address=ip_address,
            metadata={
                "sha256_hash": digest,
                "file_count": len(manifest["files"]),
                "byte_size": len(zip_bytes),
            },
        )
        self._db.commit()
        self._db.refresh(report)
        return report, manifest

    def get_report(self, report_id: uuid.UUID) -> Report:
        report = self._db.get(Report, report_id)
        if report is None:
            raise NotFoundError("Report not found.")
        return report

    def list_by_case(
        self, *, case_id: uuid.UUID, page: int = 1, page_size: int = 20
    ) -> tuple[list[Report], int]:
        total = (
            self._db.scalar(select(func.count(Report.id)).where(Report.case_id == case_id)) or 0
        )
        rows = list(
            self._db.scalars(
                select(Report)
                .where(Report.case_id == case_id)
                .order_by(Report.generated_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        return rows, int(total)

    def download_bytes(
        self,
        *,
        report: Report,
        actor_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> tuple[bytes, str, str]:
        if not report.storage_location:
            raise ConflictError("Report artifact has not been generated yet.")
        data = get_evidence_storage().get_bytes(report.storage_location)
        mime, ext = _MIME_BY_TYPE.get(report.report_type, ("application/octet-stream", "bin"))
        filename = f"cybertrace_{report.report_type}_{str(report.id)[:8]}.{ext}"
        self._audit.record(
            action="reports.download",
            actor_user_id=actor_id,
            case_id=report.case_id,
            resource_type="report",
            resource_id=str(report.id),
            ip_address=ip_address,
        )
        self._db.commit()
        return data, mime, filename

    def verify_report(
        self,
        *,
        report: Report,
        actor_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        if not report.storage_location or not report.sha256_hash:
            raise ConflictError("Report has not been generated yet.")
        storage = get_evidence_storage()
        if not storage.exists(report.storage_location):
            return {"report_id": str(report.id), "verified": False, "status": "unavailable"}
        actual = sha256_bytes(storage.get_bytes(report.storage_location))
        matched = verify_sha256_digest(actual, report.sha256_hash)
        self._audit.record(
            action="reports.verify",
            outcome="success" if matched else "failure",
            actor_user_id=actor_id,
            case_id=report.case_id,
            resource_type="report",
            resource_id=str(report.id),
            ip_address=ip_address,
            metadata={"matched": matched},
        )
        self._db.commit()
        return {
            "report_id": str(report.id),
            "expected_sha256": report.sha256_hash,
            "calculated_sha256": actual,
            "verified": matched,
            "status": "verified" if matched else "mismatch",
        }

    def get_history(self, report: Report) -> list[dict[str, Any]]:
        rows = list(
            self._db.scalars(
                select(AuditLog)
                .where(
                    AuditLog.case_id == report.case_id,
                    AuditLog.resource_id == str(report.id),
                )
                .order_by(AuditLog.created_at.desc())
            ).all()
        )
        return [
            {
                "id": str(a.id),
                "action": a.action,
                "outcome": a.outcome,
                "actor_id": str(a.actor_id) if a.actor_id else None,
                "details": a.details,
                "created_at": a.created_at.isoformat(),
            }
            for a in rows
        ]
