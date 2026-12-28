"""Intelligence extraction, correlation, and profile lead models (Tables 16-22)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, JsonVariant, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    ExecutionStatus,
    IndicatorClassification,
    IndicatorType,
    MatchType,
    ReviewStatus,
    VerificationStatus,
    sql_in_values,
)


class Indicator(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Structured indicator extracted from source records with provenance."""

    __tablename__ = "indicators"
    __table_args__ = (
        UniqueConstraint("id", "case_id", name="uq_indicators_id_case_id"),
        CheckConstraint(
            f"indicator_type IN ({sql_in_values(IndicatorType)})",
            name="ck_indicators_type_valid",
        ),
        CheckConstraint(
            f"classification IN ({sql_in_values(IndicatorClassification)})",
            name="ck_indicators_classification_valid",
        ),
        CheckConstraint(
            f"verification_status IN ({sql_in_values(VerificationStatus)})",
            name="ck_indicators_verification_status_valid",
        ),
        CheckConstraint(
            "confidence_score >= 0.0 AND confidence_score <= 1.0",
            name="ck_indicators_confidence_range",
        ),
        Index("ix_indicators_case_id", "case_id"),
        Index("ix_indicators_type_normalized", "indicator_type", "normalized_value"),
        Index("ix_indicators_case_type", "case_id", "indicator_type"),
        Index("ix_indicators_created_at", "created_at"),
    )

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    indicator_type: Mapped[str] = mapped_column(String(48), nullable=False)
    normalized_value: Mapped[str] = mapped_column(String(320), nullable=False)
    display_value: Mapped[str] = mapped_column(String(320), nullable=False)
    classification: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=IndicatorClassification.AI_INFERENCE.value,
    )
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=VerificationStatus.UNVERIFIED.value,
    )
    extracted_by_agent: Mapped[str | None] = mapped_column(String(100), nullable=True)

    sources: Mapped[list[IndicatorSource]] = relationship(
        "IndicatorSource", back_populates="indicator"
    )
    tags: Mapped[list[IndicatorTag]] = relationship("IndicatorTag", back_populates="indicator")


class IndicatorSource(Base, UUIDPrimaryKeyMixin):
    """Mandatory traceability link between an extracted indicator and a source message."""

    __tablename__ = "indicator_sources"
    __table_args__ = (
        UniqueConstraint("indicator_id", "message_id", name="uq_indicator_sources_pair"),
        Index("ix_indicator_sources_indicator_id", "indicator_id"),
        Index("ix_indicator_sources_message_id", "message_id"),
        Index("ix_indicator_sources_created_at", "created_at"),
    )

    indicator_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("indicators.id", ondelete="RESTRICT"),
        nullable=False,
    )
    message_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("messages.id", ondelete="RESTRICT"),
        nullable=False,
    )
    source_excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    extraction_method: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    indicator: Mapped[Indicator] = relationship("Indicator", back_populates="sources")


class IndicatorTag(Base, UUIDPrimaryKeyMixin):
    """Normalized tag attached to an indicator."""

    __tablename__ = "indicator_tags"
    __table_args__ = (
        UniqueConstraint("indicator_id", "tag", name="uq_indicator_tags_indicator_tag"),
        Index("ix_indicator_tags_tag", "tag"),
    )

    indicator_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("indicators.id", ondelete="CASCADE"),
        nullable=False,
    )
    tag: Mapped[str] = mapped_column(String(64), nullable=False)

    indicator: Mapped[Indicator] = relationship("Indicator", back_populates="tags")


class CorrelationRun(Base, UUIDPrimaryKeyMixin):
    """Audit record of a correlation agent execution scoped to a case."""

    __tablename__ = "correlation_runs"
    __table_args__ = (
        CheckConstraint(
            f"execution_status IN ({sql_in_values(ExecutionStatus)})",
            name="ck_correlation_runs_status_valid",
        ),
        Index("ix_correlation_runs_case_started", "case_id", "started_at"),
    )

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    agent_version: Mapped[str] = mapped_column(String(64), nullable=False)
    execution_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ExecutionStatus.QUEUED.value
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    result_summary: Mapped[dict[str, Any]] = mapped_column(
        JsonVariant, nullable=False, default=dict
    )


class Relationship(Base, UUIDPrimaryKeyMixin):
    """Intra-case relationship connecting two indicators.

    Database-enforced composite foreign keys guarantee both indicators belong
    to the exact same case_id, preventing unauthorized cross-case linking.
    """

    __tablename__ = "relationships"
    __table_args__ = (
        ForeignKeyConstraint(
            ["source_indicator_id", "case_id"],
            ["indicators.id", "indicators.case_id"],
            ondelete="RESTRICT",
            name="fk_relationships_source_same_case",
        ),
        ForeignKeyConstraint(
            ["target_indicator_id", "case_id"],
            ["indicators.id", "indicators.case_id"],
            ondelete="RESTRICT",
            name="fk_relationships_target_same_case",
        ),
        CheckConstraint(
            "source_indicator_id <> target_indicator_id",
            name="ck_relationships_no_self_loop",
        ),
        CheckConstraint(
            f"match_type IN ({sql_in_values(MatchType)})",
            name="ck_relationships_match_type_valid",
        ),
        CheckConstraint(
            f"review_status IN ({sql_in_values(ReviewStatus)})",
            name="ck_relationships_review_status_valid",
        ),
        CheckConstraint(
            "confidence_score >= 0.0 AND confidence_score <= 1.0",
            name="ck_relationships_confidence_range",
        ),
        UniqueConstraint(
            "case_id",
            "source_indicator_id",
            "target_indicator_id",
            "relationship_type",
            name="uq_relationships_case_pair_type",
        ),
        Index("ix_relationships_case_id", "case_id"),
        Index("ix_relationships_source_indicator", "source_indicator_id"),
        Index("ix_relationships_target_indicator", "target_indicator_id"),
        Index("ix_relationships_created_at", "created_at"),
    )

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    source_indicator_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    target_indicator_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    relationship_type: Mapped[str] = mapped_column(String(80), nullable=False)
    match_type: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    review_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ReviewStatus.PENDING_REVIEW.value
    )
    created_by_agent: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class Profile(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Investigation lead profile (NOT a confirmed identity unless verified)."""

    __tablename__ = "profiles"
    __table_args__ = (
        CheckConstraint(
            f"verification_status IN ({sql_in_values(VerificationStatus)})",
            name="ck_profiles_verification_status_valid",
        ),
        CheckConstraint(
            "confidence_score >= 0.0 AND confidence_score <= 1.0",
            name="ck_profiles_confidence_range",
        ),
        Index("ix_profiles_case_id", "case_id"),
        Index("ix_profiles_created_at", "created_at"),
    )

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    profile_type: Mapped[str] = mapped_column(String(64), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=VerificationStatus.UNVERIFIED.value
    )


class ProfileIndicator(Base):
    """Association linking an investigation lead profile to supporting indicators."""

    __tablename__ = "profile_indicators"
    __table_args__ = (
        CheckConstraint(
            f"association_status IN ({sql_in_values(ReviewStatus)})",
            name="ck_profile_indicators_status_valid",
        ),
        Index("ix_profile_indicators_indicator_id", "indicator_id"),
    )

    profile_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("profiles.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    indicator_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("indicators.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    association_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ReviewStatus.PENDING_REVIEW.value
    )
    linked_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    linked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
