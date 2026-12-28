"""Human-in-the-loop approval and engagement control services."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.control import Approval, EngagementControl
from app.models.enums import ApprovalStatus, ControlStatus
from app.repositories.approval_repository import ApprovalRepository
from app.services.audit_service import AuditService


class ApprovalService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._approvals = ApprovalRepository(db)
        self._audit = AuditService(db)

    def request_approval(
        self,
        *,
        case_id: uuid.UUID,
        approval_type: str,
        requested_by: uuid.UUID | None = None,
        conversation_id: uuid.UUID | None = None,
        relationship_id: uuid.UUID | None = None,
    ) -> Approval:
        approval = Approval(
            case_id=case_id,
            conversation_id=conversation_id,
            relationship_id=relationship_id,
            requested_by=requested_by,
            approval_type=approval_type.strip(),
            approval_status=ApprovalStatus.PENDING_REVIEW.value,
        )
        self._approvals.add(approval)
        self._audit.record(
            action="approvals.request",
            actor_user_id=requested_by,
            case_id=case_id,
            resource_type="approval",
            resource_id=str(approval.id),
            metadata={"approval_type": approval.approval_type},
        )
        self._db.commit()
        self._db.refresh(approval)
        return approval

    def review_approval(
        self,
        *,
        approval_id: uuid.UUID,
        reviewed_by: uuid.UUID,
        decision: ApprovalStatus,
        review_comment: str = "",
    ) -> Approval:
        approval = self._approvals.get_by_id(approval_id)
        if approval is None:
            raise NotFoundError("Approval record not found.")
        approval.reviewed_by = reviewed_by
        approval.approval_status = decision.value
        approval.review_comment = review_comment.strip() or None
        approval.reviewed_at = datetime.now(UTC)
        self._audit.record(
            action="approvals.review",
            actor_user_id=reviewed_by,
            case_id=approval.case_id,
            resource_type="approval",
            resource_id=str(approval.id),
            metadata={"decision": decision.value},
        )
        self._db.commit()
        self._db.refresh(approval)
        return approval

    def set_engagement_control(
        self,
        *,
        conversation_id: uuid.UUID,
        status: ControlStatus,
        actor_id: uuid.UUID,
        approved_scope: dict[str, object] | None = None,
    ) -> EngagementControl:
        control = self._approvals.get_control_by_conversation(conversation_id)
        if control is None:
            control = EngagementControl(
                conversation_id=conversation_id,
                control_status=status.value,
                approved_scope=dict(approved_scope or {}),
            )
            self._approvals.add_control(control)
        else:
            control.control_status = status.value
            if approved_scope is not None:
                control.approved_scope = dict(approved_scope)

        if status == ControlStatus.APPROVED:
            control.approved_by = actor_id
        elif status == ControlStatus.PAUSED:
            control.paused_by = actor_id
        elif status == ControlStatus.STOPPED:
            control.stopped_by = actor_id

        self._db.commit()
        self._db.refresh(control)
        return control
