"""AI agent run and decision traceability models (Tables 23-24)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, JsonVariant, UUIDPrimaryKeyMixin
from app.models.enums import ExecutionStatus, ReviewStatus, sql_in_values


class AgentRun(Base, UUIDPrimaryKeyMixin):
    """Execution record for an AI agent invocation (stores no secrets/raw prompts)."""

    __tablename__ = "agent_runs"
    __table_args__ = (
        CheckConstraint(
            f"execution_status IN ({sql_in_values(ExecutionStatus)})",
            name="ck_agent_runs_status_valid",
        ),
        Index("ix_agent_runs_case_id", "case_id"),
        Index("ix_agent_runs_conversation_id", "conversation_id"),
        Index("ix_agent_runs_started_at", "started_at"),
    )

    case_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=True,
    )
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conversations.id", ondelete="RESTRICT"),
        nullable=True,
    )
    agent_name: Mapped[str] = mapped_column(String(100), nullable=False)
    agent_version: Mapped[str] = mapped_column(String(64), nullable=False)
    execution_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ExecutionStatus.QUEUED.value
    )
    input_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    output_data: Mapped[dict[str, Any]] = mapped_column(JsonVariant, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    decisions: Mapped[list[AIDecision]] = relationship("AIDecision", back_populates="agent_run")


class AIDecision(Base, UUIDPrimaryKeyMixin):
    """Explainable decision record traced back to its originating agent_run."""

    __tablename__ = "ai_decisions"
    __table_args__ = (
        CheckConstraint(
            "confidence_score >= 0.0 AND confidence_score <= 1.0",
            name="ck_ai_decisions_confidence_range",
        ),
        CheckConstraint(
            f"review_status IN ({sql_in_values(ReviewStatus)})",
            name="ck_ai_decisions_review_status_valid",
        ),
        Index("ix_ai_decisions_agent_run_id", "agent_run_id"),
        Index("ix_ai_decisions_review_status", "review_status"),
        Index("ix_ai_decisions_created_at", "created_at"),
    )

    agent_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("agent_runs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    decision_type: Mapped[str] = mapped_column(String(80), nullable=False)
    decision_summary: Mapped[str] = mapped_column(Text, nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    requires_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    review_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ReviewStatus.PENDING_REVIEW.value
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    agent_run: Mapped[AgentRun] = relationship("AgentRun", back_populates="decisions")
