"""Read-only audit log query endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_permissions
from app.core.responses import paginated
from app.database.session import get_db
from app.models.user import User
from app.schemas.audit import AuditLogResponse
from app.schemas.common import ApiResponse
from app.security.rbac import Permission
from app.services.audit_service import AuditService

router = APIRouter(prefix="/audit-logs", tags=["Audit"])


@router.get("", response_model=ApiResponse[dict[str, Any]])
def list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    action: str | None = Query(default=None, max_length=128),
    outcome: str | None = Query(default=None, max_length=32),
    _: User = Depends(require_permissions(Permission.SYSTEM_AUDIT_READ)),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    rows, total = AuditService(db).list_events(
        page=page,
        page_size=page_size,
        action=action,
        outcome=outcome,
    )
    return paginated(
        [AuditLogResponse.model_validate(r).model_dump(mode="json") for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )
