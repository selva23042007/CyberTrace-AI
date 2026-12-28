"""Evidence and SHA-256 verification models (Tables 25-26)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, UUIDPrimaryKeyMixin
from app.models.enums import IntegrityStatus, VerificationResult, sql_in_values


class Evidence(Base, UUIDPrimaryKeyMixin):
    """Preserved evidence metadata with SHA-256 integrity digest (no cascade delete)."""

    __tablename__ = "evidence"
    __table_args__ = (
        CheckConstraint("file_size >= 0", name="ck_evidence_file_size_non_negative"),
        CheckConstraint(
            "length(sha256_hash) = 64",
            name="ck_evidence_sha256_length",
        ),
        CheckConstraint(
            f"integrity_status IN ({sql_in_values(IntegrityStatus)})",
            name="ck_evidence_integrity_status_valid",
        ),
        Index("ix_evidence_case_id", "case_id"),
        Index("ix_evidence_message_id", "message_id"),
        Index("ix_evidence_sha256_hash", "sha256_hash"),
        Index("ix_evidence_collected_at", "collected_at"),
    )

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("messages.id", ondelete="RESTRICT"),
        nullable=True,
    )
    evidence_type: Mapped[str] = mapped_column(String(64), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_location: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    collected_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    integrity_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=IntegrityStatus.RECORDED.value
    )

    verifications: Mapped[list[EvidenceVerification]] = relationship(
        "EvidenceVerification", back_populates="evidence"
    )


class EvidenceVerification(Base, UUIDPrimaryKeyMixin):
    """Immutable hash verification record comparing expected vs calculated SHA-256."""

    __tablename__ = "evidence_verifications"
    __table_args__ = (
        CheckConstraint("length(expected_hash) = 64", name="ck_ev_verif_expected_len"),
        CheckConstraint("length(calculated_hash) = 64", name="ck_ev_verif_calc_len"),
        CheckConstraint(
            f"verification_result IN ({sql_in_values(VerificationResult)})",
            name="ck_ev_verif_result_valid",
        ),
        Index("ix_evidence_verifications_evidence_id", "evidence_id"),
        Index("ix_evidence_verifications_verified_at", "verified_at"),
    )

    evidence_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("evidence.id", ondelete="RESTRICT"),
        nullable=False,
    )
    verification_method: Mapped[str] = mapped_column(String(64), nullable=False, default="sha256")
    expected_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    calculated_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    verification_result: Mapped[str] = mapped_column(String(32), nullable=False)
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    evidence: Mapped[Evidence] = relationship("Evidence", back_populates="verifications")
