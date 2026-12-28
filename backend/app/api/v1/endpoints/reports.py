"""Secured REST API endpoints for Investigation Reports & Evidence Bundles."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import authorize_nested_case_resource, get_client_ip, get_current_user
from app.core.responses import ok, paginated
from app.database.session import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.security.rbac import Permission
from app.services.reporting_service import ReportingService

router = APIRouter(tags=["Reports & Exports"])


class ReportCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_type: str = Field(default="pdf", min_length=2, max_length=48)


def _serialize_report(r: Any) -> dict[str, Any]:
    return {
        "id": str(r.id),
        "case_id": str(r.case_id),
        "report_type": r.report_type,
        "report_status": r.report_status,
        "sha256_hash": r.sha256_hash,
        "generated_by": str(r.generated_by) if r.generated_by else None,
        "generated_at": r.generated_at.isoformat(),
    }


@router.post(
    "/cases/{case_id}/reports",
    response_model=ApiResponse[dict[str, Any]],
    status_code=status.HTTP_201_CREATED,
)
def create_report(
    case_id: uuid.UUID,
    payload: ReportCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=case_id,
        required_permission=Permission.REPORTS_GENERATE,
        resource_type="report",
    )
    report = ReportingService(db).create_report(
        case_id=case_id,
        report_type=payload.report_type,
        actor_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    return ok(_serialize_report(report), message="Report queued.")


@router.get("/cases/{case_id}/reports", response_model=ApiResponse[dict[str, Any]])
def list_case_reports(
    case_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=case_id,
        required_permission=Permission.REPORTS_READ,
        resource_type="report",
    )
    rows, total = ReportingService(db).list_by_case(
        case_id=case_id, page=page, page_size=page_size
    )
    return paginated(
        [_serialize_report(r) for r in rows], total=total, page=page, page_size=page_size
    )


@router.get("/reports/{report_id}", response_model=ApiResponse[dict[str, Any]])
def get_report(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    svc = ReportingService(db)
    report = svc.get_report(report_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=report.case_id,
        required_permission=Permission.REPORTS_READ,
        resource_type="report",
        resource_id=report.id,
    )
    return ok(_serialize_report(report))


@router.post("/reports/{report_id}/generate", response_model=ApiResponse[dict[str, Any]])
def generate_report(
    report_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    svc = ReportingService(db)
    report = svc.get_report(report_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=report.case_id,
        required_permission=Permission.REPORTS_GENERATE,
        resource_type="report",
        resource_id=report.id,
    )
    updated = svc.generate_report(
        report=report, actor_id=current_user.id, ip_address=get_client_ip(request)
    )
    return ok(_serialize_report(updated), message="Report generated and hashed.")


@router.get("/reports/{report_id}/download")
def download_report(
    report_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    svc = ReportingService(db)
    report = svc.get_report(report_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=report.case_id,
        required_permission=Permission.REPORTS_READ,
        resource_type="report",
        resource_id=report.id,
    )
    data, mime, filename = svc.download_bytes(
        report=report, actor_id=current_user.id, ip_address=get_client_ip(request)
    )
    return Response(
        content=data,
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "X-Report-SHA256": report.sha256_hash or "",
        },
    )


@router.get("/reports/{report_id}/history", response_model=ApiResponse[list[dict[str, Any]]])
def report_history(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[list[dict[str, Any]]]:
    svc = ReportingService(db)
    report = svc.get_report(report_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=report.case_id,
        required_permission=Permission.REPORTS_READ,
        resource_type="report",
        resource_id=report.id,
    )
    return ok(svc.get_history(report))


@router.post("/reports/{report_id}/verify", response_model=ApiResponse[dict[str, Any]])
def verify_report(
    report_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    svc = ReportingService(db)
    report = svc.get_report(report_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=report.case_id,
        required_permission=Permission.REPORTS_READ,
        resource_type="report",
        resource_id=report.id,
    )
    return ok(
        svc.verify_report(
            report=report, actor_id=current_user.id, ip_address=get_client_ip(request)
        )
    )


@router.post(
    "/cases/{case_id}/evidence-bundles",
    response_model=ApiResponse[dict[str, Any]],
    status_code=status.HTTP_201_CREATED,
)
def create_evidence_bundle(
    case_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=case_id,
        required_permission=Permission.EVIDENCE_EXPORT,
        resource_type="evidence_bundle",
    )
    report, manifest = ReportingService(db).create_and_generate_bundle(
        case_id=case_id, actor_id=current_user.id, ip_address=get_client_ip(request)
    )
    return ok(
        {**_serialize_report(report), "manifest": manifest},
        message="Evidence bundle generated.",
    )


@router.get("/evidence-bundles/{bundle_id}", response_model=ApiResponse[dict[str, Any]])
def get_evidence_bundle(
    bundle_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    svc = ReportingService(db)
    report = svc.get_report(bundle_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=report.case_id,
        required_permission=Permission.EVIDENCE_READ,
        resource_type="evidence_bundle",
        resource_id=report.id,
    )
    return ok(_serialize_report(report))


@router.get("/evidence-bundles/{bundle_id}/download")
def download_evidence_bundle(
    bundle_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    svc = ReportingService(db)
    report = svc.get_report(bundle_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=report.case_id,
        required_permission=Permission.EVIDENCE_EXPORT,
        resource_type="evidence_bundle",
        resource_id=report.id,
    )
    data, mime, filename = svc.download_bytes(
        report=report, actor_id=current_user.id, ip_address=get_client_ip(request)
    )
    return Response(
        content=data,
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "X-Bundle-SHA256": report.sha256_hash or "",
        },
    )
