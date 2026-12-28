"""Audit log data-access repository (append-only operations)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog


class AuditRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def append(self, entry: AuditLog) -> AuditLog:
        self._db.add(entry)
        self._db.flush()
        return entry

    def list_paginated(
        self,
        *,
        page: int,
        page_size: int,
        action: str | None = None,
        outcome: str | None = None,
    ) -> tuple[list[AuditLog], int]:
        filters = []
        if action:
            filters.append(AuditLog.action == action.strip())
        if outcome:
            filters.append(AuditLog.outcome == outcome.strip())

        count_stmt = select(func.count()).select_from(AuditLog)
        data_stmt = select(AuditLog).order_by(AuditLog.created_at.desc())
        if filters:
            count_stmt = count_stmt.where(*filters)
            data_stmt = data_stmt.where(*filters)

        total = self._db.scalar(count_stmt) or 0
        rows = list(
            self._db.scalars(data_stmt.offset((page - 1) * page_size).limit(page_size)).all()
        )
        return rows, int(total)
