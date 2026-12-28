"""Repositories for investigator approvals and engagement controls."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.control import Approval, EngagementControl


class ApprovalRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, approval_id: uuid.UUID) -> Approval | None:
        return self._db.get(Approval, approval_id)

    def list_by_case(self, case_id: uuid.UUID) -> list[Approval]:
        stmt = (
            select(Approval)
            .where(Approval.case_id == case_id)
            .order_by(Approval.requested_at.desc())
        )
        return list(self._db.scalars(stmt).all())

    def add(self, approval: Approval) -> Approval:
        self._db.add(approval)
        self._db.flush()
        return approval

    def get_control_by_conversation(
        self, conversation_id: uuid.UUID
    ) -> EngagementControl | None:
        return self._db.scalar(
            select(EngagementControl).where(
                EngagementControl.conversation_id == conversation_id
            )
        )

    def add_control(self, control: EngagementControl) -> EngagementControl:
        self._db.add(control)
        self._db.flush()
        return control
