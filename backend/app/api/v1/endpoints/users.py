"""Admin-scoped user management and role assignment endpoints."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_permissions
from app.core.exceptions import NotFoundError
from app.core.responses import ok, paginated
from app.database.session import get_db
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.common import ApiResponse
from app.schemas.user import (
    RoleAssignmentRequest,
    UserCreateRequest,
    UserStatusUpdateRequest,
    UserSummaryResponse,
    UserUpdateRequest,
)
from app.security.rbac import Permission
from app.services.auth_service import AuthService

router = APIRouter(prefix="/users", tags=["Users"])


def _to_summary(user: User) -> UserSummaryResponse:
    return UserSummaryResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        is_verified=user.is_verified,
        roles=user.role_names,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


@router.get("", response_model=ApiResponse[dict[str, Any]])
@router.get("/", response_model=ApiResponse[dict[str, Any]], include_in_schema=False)
def list_users(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: User = Depends(require_permissions(Permission.USERS_READ)),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    users, total = UserRepository(db).list_paginated(page=page, page_size=page_size)
    return paginated(
        [_to_summary(u).model_dump(mode="json") for u in users],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "",
    response_model=ApiResponse[UserSummaryResponse],
    status_code=status.HTTP_201_CREATED,
)
@router.post(
    "/",
    response_model=ApiResponse[UserSummaryResponse],
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def create_user(
    payload: UserCreateRequest,
    request: Request,
    actor: User = Depends(require_permissions(Permission.USERS_CREATE)),
    db: Session = Depends(get_db),
) -> ApiResponse[UserSummaryResponse]:
    user = AuthService(db).create_user(
        request=payload,
        actor=actor,
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )
    return ok(_to_summary(user), message="User created.")


@router.get("/{user_id}", response_model=ApiResponse[UserSummaryResponse])
def get_user(
    user_id: uuid.UUID,
    _: User = Depends(require_permissions(Permission.USERS_READ)),
    db: Session = Depends(get_db),
) -> ApiResponse[UserSummaryResponse]:
    user = UserRepository(db).get_by_id(user_id)
    if user is None:
        raise NotFoundError("User not found.")
    return ok(_to_summary(user))


@router.patch("/{user_id}", response_model=ApiResponse[UserSummaryResponse])
def update_user(
    user_id: uuid.UUID,
    payload: UserUpdateRequest,
    request: Request,
    actor: User = Depends(require_permissions(Permission.USERS_UPDATE)),
    db: Session = Depends(get_db),
) -> ApiResponse[UserSummaryResponse]:
    user = AuthService(db).update_user(
        user_id=user_id,
        payload=payload,
        actor=actor,
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )
    return ok(_to_summary(user), message="User updated.")


@router.patch("/{user_id}/status", response_model=ApiResponse[UserSummaryResponse])
def update_user_status(
    user_id: uuid.UUID,
    payload: UserStatusUpdateRequest,
    request: Request,
    actor: User = Depends(require_permissions(Permission.USERS_DISABLE)),
    db: Session = Depends(get_db),
) -> ApiResponse[UserSummaryResponse]:
    user = AuthService(db).set_user_active_status(
        user_id=user_id,
        is_active=payload.is_active,
        actor=actor,
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )
    return ok(_to_summary(user), message="User status updated.")


@router.post("/{user_id}/roles", response_model=ApiResponse[UserSummaryResponse])
def assign_role(
    user_id: uuid.UUID,
    payload: RoleAssignmentRequest,
    request: Request,
    actor: User = Depends(require_permissions(Permission.USERS_MANAGE_ROLES)),
    db: Session = Depends(get_db),
) -> ApiResponse[UserSummaryResponse]:
    user = AuthService(db).assign_role(
        user_id=user_id,
        role_id=payload.role_id,
        actor=actor,
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )
    return ok(_to_summary(user), message="Role assigned.")


@router.delete("/{user_id}/roles/{role_id}", response_model=ApiResponse[UserSummaryResponse])
def remove_role(
    user_id: uuid.UUID,
    role_id: uuid.UUID,
    request: Request,
    actor: User = Depends(require_permissions(Permission.USERS_MANAGE_ROLES)),
    db: Session = Depends(get_db),
) -> ApiResponse[UserSummaryResponse]:
    user = AuthService(db).remove_role(
        user_id=user_id,
        role_id=role_id,
        actor=actor,
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )
    return ok(_to_summary(user), message="Role removed.")


@router.post("/{user_id}/mfa/reset", response_model=ApiResponse[dict[str, str]])
def admin_reset_user_mfa(
    user_id: uuid.UUID,
    request: Request,
    actor: User = Depends(require_permissions(Permission.USERS_MANAGE_ROLES)),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, str]]:
    AuthService(db).admin_reset_mfa(
        target_user_id=user_id,
        actor=actor,
        ip_address=get_client_ip(request),
    )
    return ok({"status": "mfa_reset", "user_id": str(user_id)}, message="User MFA reset.")
