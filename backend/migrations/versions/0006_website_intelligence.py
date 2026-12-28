"""Add website intelligence tables for controlled e-commerce testing.

Revision ID: 0006_website_intelligence
Revises: 0005_mfa_and_security
Create Date: 2026-12-27
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006_website_intelligence"
down_revision = "0005_mfa_and_security"
branch_labels = None
depends_on = None

_JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "website_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "case_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("cases.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "created_by",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("adapter_id", sa.String(64), nullable=False),
        sa.Column("approved_domain", sa.String(255), nullable=False),
        sa.Column("target_url", sa.String(1024), nullable=False),
        sa.Column("purpose", sa.String(500), nullable=False, server_default=""),
        sa.Column("status", sa.String(32), nullable=False, server_default="created"),
        sa.Column("session_config", _JSON_TYPE, nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "stopped_by",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('created', 'running', 'paused', 'completed', 'failed', 'stopped')",
            name="ck_website_sessions_status_valid",
        ),
    )
    op.create_index("ix_website_sessions_case_id", "website_sessions", ["case_id"])
    op.create_index("ix_website_sessions_status", "website_sessions", ["status"])

    op.create_table(
        "website_interaction_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "session_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("website_sessions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("page_url", sa.String(1024), nullable=True),
        sa.Column("detail", sa.Text(), nullable=False, server_default=""),
        sa.Column("event_metadata", _JSON_TYPE, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_website_events_session_created",
        "website_interaction_events",
        ["session_id", "created_at"],
    )

    op.create_table(
        "website_extractions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "session_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("website_sessions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "case_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("cases.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "evidence_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("evidence.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("adapter_id", sa.String(64), nullable=False),
        sa.Column("field_name", sa.String(80), nullable=False),
        sa.Column("extracted_value", sa.Text(), nullable=False),
        sa.Column("source_url", sa.String(1024), nullable=False),
        sa.Column("source_page_title", sa.String(500), nullable=False, server_default=""),
        sa.Column(
            "classification",
            sa.String(32),
            nullable=False,
            server_default="directly_observed",
        ),
        sa.Column("validation_status", sa.String(32), nullable=False, server_default="validated"),
        sa.Column(
            "extracted_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "classification IN ('directly_observed', 'unverified_claim', 'ai_inference')",
            name="ck_website_extractions_classification_valid",
        ),
    )
    op.create_index("ix_website_extractions_session_id", "website_extractions", ["session_id"])
    op.create_index("ix_website_extractions_case_id", "website_extractions", ["case_id"])


def downgrade() -> None:
    op.drop_table("website_extractions")
    op.drop_table("website_interaction_events")
    op.drop_table("website_sessions")
