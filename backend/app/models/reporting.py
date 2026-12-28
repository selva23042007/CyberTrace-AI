"""Reporting and user notification models (Tables 30-31)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, UUIDPrimaryKeyMixin
from app.models.enums import ReportStatus, sql_in_values


class Report(Base, UUIDPrimaryKeyMixin):
    """Generated case export metadata with SHA-256 integrity hash."""

    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint(
            f"report_status IN ({sql_in_values(ReportStatus)})",
            name="ck_reports_status_valid",
        ),
        CheckConstraint(
            "sha256_hash IS NULL OR length(sha256_hash) = 64",
            name="ck_reports_sha256_length",
        ),
        Index("ix_reports_case_generated", "case_id", "generated_at"),
        Index("ix_reports_generated_by", "generated_by"),
    )

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    generated_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    report_type: Mapped[str] = mapped_column(String(48), nullable=False)
    report_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ReportStatus.QUEUED.value
    )
    storage_location: Mapped[str | None] = mapped_column(String(512), nullable=True)
    sha256_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Notification(Base, UUIDPrimaryKeyMixin):
    """Targeted operator notification for reviews, alerts, and status changes."""

    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_user_unread_created", "user_id", "is_read", "created_at"),
        Index("ix_notifications_case_id", "case_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="SET NULL"),
        nullable=True,
    )
    notification_type: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
