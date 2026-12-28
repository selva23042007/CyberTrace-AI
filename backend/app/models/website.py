"""ORM models for controlled website interaction sessions, events, and extractions."""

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
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, JsonVariant, TimestampMixin, UUIDPrimaryKeyMixin

WEBSITE_SESSION_STATUS_SQL = "'created', 'running', 'paused', 'completed', 'failed', 'stopped'"


class WebsiteSession(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Authorized browser interaction session bound to a case and approved domain."""

    __tablename__ = "website_sessions"
    __table_args__ = (
        CheckConstraint(
            f"status IN ({WEBSITE_SESSION_STATUS_SQL})",
            name="ck_website_sessions_status_valid",
        ),
        Index("ix_website_sessions_case_id", "case_id"),
        Index("ix_website_sessions_status", "status"),
    )

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    adapter_id: Mapped[str] = mapped_column(String(64), nullable=False)
    approved_domain: Mapped[str] = mapped_column(String(255), nullable=False)
    target_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    purpose: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="created")
    session_config: Mapped[dict[str, Any]] = mapped_column(
        JsonVariant, nullable=False, default=dict
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stopped_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class WebsiteInteractionEvent(Base, UUIDPrimaryKeyMixin):
    """Immutable navigation, extraction, lifecycle, or error event in a website session."""

    __tablename__ = "website_interaction_events"
    __table_args__ = (Index("ix_website_events_session_created", "session_id", "created_at"),)

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("website_sessions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    page_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")
    event_metadata: Mapped[dict[str, Any]] = mapped_column(
        JsonVariant, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class WebsiteExtraction(Base, UUIDPrimaryKeyMixin):
    """Extracted synthetic website field linked to source URL and optional Evidence record."""

    __tablename__ = "website_extractions"
    __table_args__ = (
        CheckConstraint(
            "classification IN ('directly_observed', 'unverified_claim', 'ai_inference')",
            name="ck_website_extractions_classification_valid",
        ),
        Index("ix_website_extractions_session_id", "session_id"),
        Index("ix_website_extractions_case_id", "case_id"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("website_sessions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    evidence_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("evidence.id", ondelete="SET NULL"),
        nullable=True,
    )
    adapter_id: Mapped[str] = mapped_column(String(64), nullable=False)
    field_name: Mapped[str] = mapped_column(String(80), nullable=False)
    extracted_value: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    source_page_title: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    classification: Mapped[str] = mapped_column(
        String(32), nullable=False, default="directly_observed"
    )
    validation_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="validated"
    )
    extracted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
