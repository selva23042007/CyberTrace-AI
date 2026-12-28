"""Authenticated system metadata and honest module implementation catalog."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import require_permissions
from app.core.constants import PLATFORM_MODULES
from app.core.responses import ok
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.health import ModuleItemResponse
from app.security.rbac import Permission

router = APIRouter(prefix="/system", tags=["System"])


@router.get("/modules", response_model=ApiResponse[list[ModuleItemResponse]])
def list_modules(
    _: User = Depends(require_permissions(Permission.SYSTEM_READ)),
) -> ApiResponse[list[ModuleItemResponse]]:
    items = [
        ModuleItemResponse(
            id=m.id,
            number=m.number,
            name=m.name,
            status=m.status.value,
            summary=m.summary,
            target_phase=m.target_phase,
        )
        for m in PLATFORM_MODULES
    ]
    return ok(items)
