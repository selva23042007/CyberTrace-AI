"""Audit logging service capturing actor, request correlation, and outcomes."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import request_id_var
from app.models.audit_log import AuditLog
from app.repositories.audit_repository import AuditRepository


class AuditService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._repo = AuditRepository(db)

    def record(
        self,
        *,
        action: str,
        outcome: str = "success",
        actor_user_id: uuid.UUID | None = None,
        actor_email: str | None = None,
        case_id: uuid.UUID | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        description: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> AuditLog:
        entry = AuditLog(
            actor_user_id=actor_user_id,
            actor_email=actor_email,
            case_id=case_id,
            action=action,
            outcome=outcome,
            resource_type=resource_type,
            resource_id=resource_id,
            request_id=request_id_var.get(),
            ip_address=ip_address,
            user_agent=(user_agent or "")[:255] or None,
            description=description,
            metadata_json=metadata or {},
        )
        return self._repo.append(entry)

    def list_events(
        self,
        *,
        page: int,
        page_size: int,
        action: str | None = None,
        outcome: str | None = None,
    ) -> tuple[list[AuditLog], int]:
        return self._repo.list_paginated(
            page=page,
            page_size=page_size,
            action=action,
            outcome=outcome,
        )
