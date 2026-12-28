"""Enterprise investigation and case management models (Task 02 + Task 04)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, synonym

from app.database.base import Base, JsonVariant, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    CaseAccessLevel,
    CaseMemberRole,
    CaseNoteType,
    CasePriority,
    CaseSeverity,
    CaseStatus,
    sql_in_values,
)


class CaseReferenceCounter(Base):
    """Per-year atomic counter powering concurrency-safe CYB-YYYY-XXXXXX references."""

    __tablename__ = "case_reference_counters"

    year: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    last_sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class Case(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Authorized investigation case with optimistic concurrency control."""

    __tablename__ = "cases"
    __table_args__ = (
        UniqueConstraint("case_reference", name="uq_cases_reference"),
        CheckConstraint(
            f"priority IN ({sql_in_values(CasePriority)})",
            name="ck_cases_priority_valid",
        ),
        CheckConstraint(
            f"severity IN ({sql_in_values(CaseSeverity)})",
            name="ck_cases_severity_valid",
        ),
        CheckConstraint(
            f"status IN ({sql_in_values(CaseStatus)})",
            name="ck_cases_status_valid",
        ),
        CheckConstraint("version >= 1", name="ck_cases_version_positive"),
        Index("ix_cases_status_priority", "status", "priority"),
        Index("ix_cases_severity", "severity"),
        Index("ix_cases_created_at", "created_at"),
        Index("ix_cases_assigned_to", "assigned_to"),
    )

    case_reference: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    case_type: Mapped[str] = mapped_column(String(80), nullable=False)
    priority: Mapped[str] = mapped_column(
        String(24), nullable=False, default=CasePriority.MEDIUM.value
    )
    severity: Mapped[str] = mapped_column(
        String(24), nullable=False, default=CaseSeverity.MEDIUM.value
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=CaseStatus.DRAFT.value)
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    members: Mapped[list[CaseMember]] = relationship(
        "CaseMember", back_populates="case", passive_deletes=True
    )
    notes: Mapped[list[CaseNote]] = relationship(
        "CaseNote", back_populates="case", passive_deletes=True
    )
    status_history: Mapped[list[CaseStatusHistory]] = relationship(
        "CaseStatusHistory", back_populates="case", passive_deletes=True
    )
    assignment_history: Mapped[list[CaseAssignmentHistory]] = relationship(
        "CaseAssignmentHistory", back_populates="case", passive_deletes=True
    )
    activities: Mapped[list[CaseActivity]] = relationship(
        "CaseActivity", back_populates="case", passive_deletes=True
    )
    tags: Mapped[list[CaseTag]] = relationship(
        "CaseTag",
        secondary="case_tag_links",
        back_populates="cases",
        lazy="selectin",
    )


class CaseMember(Base, UUIDPrimaryKeyMixin):
    """Explicit case membership grant supporting soft removal without losing history."""

    __tablename__ = "case_members"
    __table_args__ = (
        CheckConstraint(
            f"access_level IN ({sql_in_values(CaseAccessLevel)})",
            name="ck_case_members_access_level_valid",
        ),
        CheckConstraint(
            f"member_role IN ({sql_in_values(CaseMemberRole)})",
            name="ck_case_members_member_role_valid",
        ),
        Index(
            "uq_case_members_active_case_user",
            "case_id",
            "user_id",
            unique=True,
            postgresql_where=text("is_active = true"),
            sqlite_where=text("is_active = 1"),
        ),
        Index("ix_case_members_case_id", "case_id"),
        Index("ix_case_members_user_id", "user_id"),
        Index("ix_case_members_case_active", "case_id", "is_active"),
    )

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    access_level: Mapped[str] = mapped_column(
        String(32), nullable=False, default=CaseAccessLevel.READ_ONLY.value
    )
    member_role: Mapped[str] = mapped_column(
        String(32), nullable=False, default=CaseMemberRole.OBSERVER.value
    )
    added_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    case: Mapped[Case] = relationship("Case", back_populates="members")


class CaseNote(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Investigation note preserving authorship and edit history (no hard delete API)."""

    __tablename__ = "case_notes"
    __table_args__ = (
        CheckConstraint(
            f"note_type IN ({sql_in_values(CaseNoteType)})",
            name="ck_case_notes_type_valid",
        ),
        Index("ix_case_notes_case_created", "case_id", "created_at"),
        Index("ix_case_notes_author_id", "author_id"),
    )

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    author_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    note_type: Mapped[str] = mapped_column(
        String(40), nullable=False, default=CaseNoteType.GENERAL.value
    )
    note: Mapped[str] = mapped_column(Text, nullable=False)
    is_internal: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    edited_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    content = synonym("note")

    case: Mapped[Case] = relationship("Case", back_populates="notes")
    revisions: Mapped[list[CaseNoteRevision]] = relationship(
        "CaseNoteRevision", back_populates="note", passive_deletes=True
    )


class CaseNoteRevision(Base, UUIDPrimaryKeyMixin):
    """Immutable revision snapshot captured whenever an investigation note is edited."""

    __tablename__ = "case_note_revisions"
    __table_args__ = (Index("ix_case_note_revisions_note_edited", "note_id", "edited_at"),)

    note_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("case_notes.id", ondelete="RESTRICT"),
        nullable=False,
    )
    previous_content: Mapped[str] = mapped_column(Text, nullable=False)
    edited_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    edited_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    note: Mapped[CaseNote] = relationship("CaseNote", back_populates="revisions")


class CaseStatusHistory(Base, UUIDPrimaryKeyMixin):
    """Immutable log of case lifecycle transitions."""

    __tablename__ = "case_status_history"
    __table_args__ = (
        CheckConstraint(
            f"new_status IN ({sql_in_values(CaseStatus)})",
            name="ck_case_status_history_new_status_valid",
        ),
        Index("ix_case_status_history_case_created", "case_id", "created_at"),
    )

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    previous_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_status: Mapped[str] = mapped_column(String(32), nullable=False)
    changed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    changed_at = synonym("created_at")

    case: Mapped[Case] = relationship("Case", back_populates="status_history")


class CaseAssignmentHistory(Base, UUIDPrimaryKeyMixin):
    """Immutable primary-investigator assignment history."""

    __tablename__ = "case_assignment_history"
    __table_args__ = (
        Index("ix_case_assignment_history_case_time", "case_id", "assigned_at"),
    )

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    previous_assignee_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    new_assignee_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    case: Mapped[Case] = relationship("Case", back_populates="assignment_history")


class CaseTag(Base, UUIDPrimaryKeyMixin):
    """Normalized reusable tag for categorizing cases."""

    __tablename__ = "case_tags"
    __table_args__ = (UniqueConstraint("name", name="uq_case_tags_name"),)

    name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    cases: Mapped[list[Case]] = relationship(
        "Case",
        secondary="case_tag_links",
        back_populates="tags",
    )


class CaseTagLink(Base):
    """Many-to-many association linking cases and tags."""

    __tablename__ = "case_tag_links"
    __table_args__ = (Index("ix_case_tag_links_tag_id", "tag_id"),)

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    tag_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("case_tags.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    added_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CaseActivity(Base, UUIDPrimaryKeyMixin):
    """Operational case activity timeline (distinct from security audit_logs)."""

    __tablename__ = "case_activities"
    __table_args__ = (
        Index("ix_case_activities_case_created", "case_id", "created_at"),
        Index("ix_case_activities_type", "activity_type"),
    )

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    activity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JsonVariant, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    activity_metadata = synonym("metadata_json")

    case: Mapped[Case] = relationship("Case", back_populates="activities")
