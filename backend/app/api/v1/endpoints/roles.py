"""Read-only RBAC role and permission catalog endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import require_permissions
from app.core.responses import ok
from app.database.session import get_db
from app.models.user import User
from app.repositories.auth_repository import RolePermissionRepository
from app.schemas.common import ApiResponse
from app.schemas.user import PermissionResponse, RoleResponse
from app.security.rbac import Permission, resolve_permissions

roles_router = APIRouter(prefix="/roles", tags=["RBAC"])
permissions_router = APIRouter(prefix="/permissions", tags=["RBAC"])


@roles_router.get("", response_model=ApiResponse[list[RoleResponse]])
@roles_router.get("/", response_model=ApiResponse[list[RoleResponse]], include_in_schema=False)
def list_roles(
    _: User = Depends(require_permissions(Permission.USERS_READ)),
    db: Session = Depends(get_db),
) -> ApiResponse[list[RoleResponse]]:
    roles = RolePermissionRepository(db).list_roles()
    return ok(
        [
            RoleResponse(
                id=r.id,
                name=r.name,
                description=r.description,
                is_system=r.is_system,
                permissions=sorted(
                    {p.permission_key for p in r.permissions}
                    | {p.value for p in resolve_permissions([r.name])}
                ),
            )
            for r in roles
        ]
    )


@permissions_router.get("", response_model=ApiResponse[list[PermissionResponse]])
@permissions_router.get(
    "/", response_model=ApiResponse[list[PermissionResponse]], include_in_schema=False
)
def list_permissions(
    _: User = Depends(require_permissions(Permission.USERS_READ)),
    db: Session = Depends(get_db),
) -> ApiResponse[list[PermissionResponse]]:
    perms = RolePermissionRepository(db).list_permissions()
    return ok([PermissionResponse.model_validate(p) for p in perms])
