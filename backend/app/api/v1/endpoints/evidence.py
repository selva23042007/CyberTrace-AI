"""Evidence Vault REST API endpoints using centralized nested-case authorization."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import authorize_nested_case_resource, get_client_ip, get_current_user
from app.core.responses import ok, paginated
from app.database.session import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.evidence import (
    EvidenceExportManifest,
    EvidenceResponse,
    EvidenceVerificationResponse,
)
from app.security.rbac import Permission
from app.services.evidence_service import EvidenceService

router = APIRouter(tags=["Evidence"])


@router.post(
    "/cases/{case_id}/evidence",
    response_model=ApiResponse[EvidenceResponse],
    status_code=status.HTTP_201_CREATED,
)
async def upload_evidence(
    case_id: uuid.UUID,
    request: Request,
    file: UploadFile = File(...),
    evidence_type: str = Form(default="artifact", max_length=64),
    message_id: uuid.UUID | None = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[EvidenceResponse]:
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=case_id,
        required_permission=Permission.EVIDENCE_CREATE,
        resource_type="evidence",
    )
    data = await file.read()
    item = EvidenceService(db).upload_evidence(
        case_id=case_id,
        filename=file.filename or "artifact.bin",
        declared_mime_type=file.content_type,
        data=data,
        evidence_type=evidence_type,
        collected_by=current_user.id,
        message_id=message_id,
        ip_address=get_client_ip(request),
    )
    return ok(EvidenceResponse.model_validate(item), message="Evidence uploaded and hashed.")


@router.get("/cases/{case_id}/evidence", response_model=ApiResponse[dict[str, Any]])
def list_case_evidence(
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
        required_permission=Permission.EVIDENCE_READ,
        resource_type="evidence",
    )
    rows, total = EvidenceService(db).list_by_case(
        case_id=case_id, page=page, page_size=page_size
    )
    return paginated(
        [EvidenceResponse.model_validate(i).model_dump(mode="json") for i in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/cases/{case_id}/evidence/export", response_model=ApiResponse[EvidenceExportManifest])
def export_case_evidence_manifest(
    case_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[EvidenceExportManifest]:
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=case_id,
        required_permission=Permission.EVIDENCE_EXPORT,
        resource_type="evidence",
    )
    manifest = EvidenceService(db).build_export_manifest(
        case_id=case_id,
        actor_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    return ok(manifest)


@router.get("/evidence/{evidence_id}", response_model=ApiResponse[EvidenceResponse])
def get_evidence(
    evidence_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[EvidenceResponse]:
    service = EvidenceService(db)
    item = service.get_by_id(evidence_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=item.case_id,
        required_permission=Permission.EVIDENCE_READ,
        resource_type="evidence",
        resource_id=item.id,
    )
    return ok(EvidenceResponse.model_validate(item))


@router.get("/evidence/{evidence_id}/download")
def download_evidence(
    evidence_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    service = EvidenceService(db)
    item = service.get_by_id(evidence_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=item.case_id,
        required_permission=Permission.EVIDENCE_READ,
        resource_type="evidence",
        resource_id=item.id,
    )
    payload = service.download_bytes(
        item=item, actor_id=current_user.id, ip_address=get_client_ip(request)
    )
    return Response(
        content=payload,
        media_type=item.mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{item.file_name}"',
            "X-Content-Type-Options": "nosniff",
            "X-Evidence-SHA256": item.sha256_hash,
        },
    )


@router.post(
    "/evidence/{evidence_id}/verify",
    response_model=ApiResponse[EvidenceVerificationResponse],
)
def verify_evidence(
    evidence_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[EvidenceVerificationResponse]:
    service = EvidenceService(db)
    item = service.get_by_id(evidence_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=item.case_id,
        required_permission=Permission.EVIDENCE_VERIFY,
        resource_type="evidence",
        resource_id=item.id,
    )
    verification = service.verify_stored_evidence(
        item=item,
        verified_by=current_user.id,
        ip_address=get_client_ip(request),
    )
    return ok(
        EvidenceVerificationResponse.model_validate(verification),
        message=f"Verification result: {verification.verification_result}",
    )


@router.get(
    "/evidence/{evidence_id}/verifications",
    response_model=ApiResponse[list[EvidenceVerificationResponse]],
)
def list_evidence_verifications(
    evidence_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[list[EvidenceVerificationResponse]]:
    service = EvidenceService(db)
    item = service.get_by_id(evidence_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=item.case_id,
        required_permission=Permission.EVIDENCE_READ,
        resource_type="evidence",
        resource_id=item.id,
    )
    rows = service.list_verifications(item.id)
    return ok([EvidenceVerificationResponse.model_validate(r) for r in rows])
