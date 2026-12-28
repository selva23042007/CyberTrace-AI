"""Human-in-the-loop approval and engagement control models (Tables 27-28)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, JsonVariant, UUIDPrimaryKeyMixin
from app.models.enums import ApprovalStatus, ControlStatus, sql_in_values


class Approval(Base, UUIDPrimaryKeyMixin):
    """Mandatory investigator review/approval record for AI or case actions."""

    __tablename__ = "approvals"
    __table_args__ = (
        CheckConstraint(
            f"approval_status IN ({sql_in_values(ApprovalStatus)})",
            name="ck_approvals_status_valid",
        ),
        Index("ix_approvals_case_id", "case_id"),
        Index("ix_approvals_conversation_id", "conversation_id"),
        Index("ix_approvals_status_requested", "approval_status", "requested_at"),
    )

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conversations.id", ondelete="RESTRICT"),
        nullable=True,
    )
    relationship_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("relationships.id", ondelete="RESTRICT"),
        nullable=True,
    )
    requested_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approval_type: Mapped[str] = mapped_column(String(80), nullable=False)
    approval_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ApprovalStatus.PENDING_REVIEW.value
    )
    review_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EngagementControl(Base, UUIDPrimaryKeyMixin):
    """Per-conversation authorization boundary and kill-switch state."""

    __tablename__ = "engagement_controls"
    __table_args__ = (
        UniqueConstraint("conversation_id", name="uq_engagement_controls_conversation"),
        CheckConstraint(
            f"control_status IN ({sql_in_values(ControlStatus)})",
            name="ck_engagement_controls_status_valid",
        ),
        Index("ix_engagement_controls_status", "control_status"),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conversations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    control_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ControlStatus.PENDING_REVIEW.value
    )
    approved_scope: Mapped[dict[str, Any]] = mapped_column(
        JsonVariant, nullable=False, default=dict
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    paused_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    stopped_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
