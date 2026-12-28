"""Enterprise PostgreSQL schema: RBAC extensions, cases, connectors, conversations,
intelligence extraction/correlation, profiles, AI runs, evidence, controls, reporting.

Adds 27 new tables and extends `user_roles` (`assigned_by`) and `audit_logs` (`case_id`)
for a total of 31 normalized relational tables.

Revision ID: 0002_enterprise_schema
Revises: 0001_initial_foundation
Create Date: 2026-12-23
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_enterprise_schema"
down_revision: str | None = "0001_initial_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _json_type() -> sa.JSON:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def _now() -> sa.TextClause:
    return sa.text("CURRENT_TIMESTAMP")


def upgrade() -> None:
    json_type = _json_type()

    # -------------------------------------------------------------------------
    # A. User & Access Management extensions (Tables 3, 5 + user_roles FK)
    # -------------------------------------------------------------------------
    op.create_table(
        "permissions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("permission_key", sa.String(length=100), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False, server_default=""),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("permission_key", name="uq_permissions_key"),
    )
    op.create_index("ix_permissions_permission_key", "permissions", ["permission_key"])

    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("permission_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["permission_id"], ["permissions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("role_id", "permission_id"),
    )

    with op.batch_alter_table("user_roles") as batch_op:
        batch_op.add_column(sa.Column("assigned_by", sa.Uuid(as_uuid=True), nullable=True))
        batch_op.create_foreign_key(
            "fk_user_roles_assigned_by",
            "users",
            ["assigned_by"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_user_roles_assigned_by", ["assigned_by"])

    # -------------------------------------------------------------------------
    # B. Investigation & Case Management (Tables 6-9)
    # -------------------------------------------------------------------------
    op.create_table(
        "cases",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("case_reference", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("case_type", sa.String(length=80), nullable=False),
        sa.Column("priority", sa.String(length=24), nullable=False, server_default="medium"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="draft"),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("assigned_to", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.CheckConstraint(
            "priority IN ('low', 'medium', 'high', 'critical')",
            name="ck_cases_priority_valid",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'authorized', 'active', 'paused', "
            "'under_review', 'closed', 'archived')",
            name="ck_cases_status_valid",
        ),
        sa.ForeignKeyConstraint(["assigned_to"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("case_reference", name="uq_cases_reference"),
    )
    op.create_index("ix_cases_case_reference", "cases", ["case_reference"])
    op.create_index("ix_cases_created_by", "cases", ["created_by"])
    op.create_index("ix_cases_assigned_to", "cases", ["assigned_to"])
    op.create_index("ix_cases_status_priority", "cases", ["status", "priority"])
    op.create_index("ix_cases_created_at", "cases", ["created_at"])

    op.create_table(
        "case_members",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "access_level", sa.String(length=32), nullable=False, server_default="read_only"
        ),
        sa.Column("added_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("added_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.CheckConstraint(
            "access_level IN ('owner', 'editor', 'reviewer', 'read_only')",
            name="ck_case_members_access_level_valid",
        ),
        sa.ForeignKeyConstraint(["added_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("case_id", "user_id", name="uq_case_members_case_user"),
    )
    op.create_index("ix_case_members_case_id", "case_members", ["case_id"])
    op.create_index("ix_case_members_user_id", "case_members", ["user_id"])

    op.create_table(
        "case_notes",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("author_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_case_notes_case_created", "case_notes", ["case_id", "created_at"])
    op.create_index("ix_case_notes_author_id", "case_notes", ["author_id"])

    op.create_table(
        "case_status_history",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("previous_status", sa.String(length=32), nullable=True),
        sa.Column("new_status", sa.String(length=32), nullable=False),
        sa.Column("changed_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.CheckConstraint(
            "new_status IN ('draft', 'authorized', 'active', 'paused', "
            "'under_review', 'closed', 'archived')",
            name="ck_case_status_history_new_status_valid",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["changed_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_case_status_history_case_created", "case_status_history", ["case_id", "created_at"]
    )
    op.create_index("ix_case_status_history_created_at", "case_status_history", ["created_at"])

    # -------------------------------------------------------------------------
    # C. Platform & Connector Management (Tables 10-12)
    # -------------------------------------------------------------------------
    op.create_table(
        "platforms",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("platform_name", sa.String(length=100), nullable=False),
        sa.Column("platform_type", sa.String(length=64), nullable=False),
        sa.Column("integration_method", sa.String(length=64), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("platform_name", name="uq_platforms_name"),
    )
    op.create_index("ix_platforms_platform_name", "platforms", ["platform_name"])

    op.create_table(
        "connected_accounts",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("platform_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("display_name", sa.String(length=160), nullable=False),
        sa.Column("external_account_id", sa.String(length=160), nullable=False),
        sa.Column(
            "connection_status",
            sa.String(length=32),
            nullable=False,
            server_default="unconfigured",
        ),
        sa.Column("last_connected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.CheckConstraint(
            "connection_status IN ('unconfigured', 'connected', 'disconnected', "
            "'error', 'disabled')",
            name="ck_connected_accounts_status_valid",
        ),
        sa.ForeignKeyConstraint(["platform_id"], ["platforms.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "platform_id",
            "external_account_id",
            name="uq_connected_accounts_platform_external",
        ),
    )
    op.create_index("ix_connected_accounts_platform_id", "connected_accounts", ["platform_id"])

    op.create_table(
        "connector_events",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("connected_account_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("external_event_id", sa.String(length=160), nullable=False),
        sa.Column("event_payload", json_type, nullable=False),
        sa.Column(
            "processing_status", sa.String(length=32), nullable=False, server_default="pending"
        ),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "processing_status IN ('pending', 'processing', 'processed', 'failed', 'ignored')",
            name="ck_connector_events_status_valid",
        ),
        sa.ForeignKeyConstraint(
            ["connected_account_id"], ["connected_accounts.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "connected_account_id",
            "external_event_id",
            name="uq_connector_events_account_external",
        ),
    )
    op.create_index(
        "ix_connector_events_account_received",
        "connector_events",
        ["connected_account_id", "received_at"],
    )
    op.create_index(
        "ix_connector_events_processing_status", "connector_events", ["processing_status"]
    )

    # -------------------------------------------------------------------------
    # D. Conversation Management (Tables 13-15)
    # -------------------------------------------------------------------------
    op.create_table(
        "conversations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("connected_account_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("external_conversation_id", sa.String(length=160), nullable=False),
        sa.Column(
            "conversation_status", sa.String(length=32), nullable=False, server_default="open"
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.CheckConstraint(
            "conversation_status IN ('open', 'paused', 'awaiting_review', 'closed', 'archived')",
            name="ck_conversations_status_valid",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["connected_account_id"], ["connected_accounts.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "connected_account_id",
            "external_conversation_id",
            name="uq_conversations_account_external",
        ),
        sa.UniqueConstraint("id", "case_id", name="uq_conversations_id_case_id"),
    )
    op.create_index("ix_conversations_case_id", "conversations", ["case_id"])
    op.create_index("ix_conversations_account_id", "conversations", ["connected_account_id"])
    op.create_index("ix_conversations_created_at", "conversations", ["created_at"])

    op.create_table(
        "messages",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("conversation_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("external_message_id", sa.String(length=160), nullable=False),
        sa.Column("sender_type", sa.String(length=32), nullable=False),
        sa.Column("sender_external_id", sa.String(length=160), nullable=True),
        sa.Column("message_content", sa.Text(), nullable=False),
        sa.Column("message_type", sa.String(length=32), nullable=False, server_default="text"),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.Column("source_metadata", json_type, nullable=False),
        sa.CheckConstraint(
            "sender_type IN ('external_participant', 'sandbox_agent', 'investigator', 'system')",
            name="ck_messages_sender_type_valid",
        ),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "conversation_id",
            "external_message_id",
            name="uq_messages_conversation_external",
        ),
    )
    op.create_index("ix_messages_conversation_sent", "messages", ["conversation_id", "sent_at"])
    op.create_index("ix_messages_received_at", "messages", ["received_at"])

    op.create_table(
        "conversation_events",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("conversation_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_conversation_events_conversation_created",
        "conversation_events",
        ["conversation_id", "created_at"],
    )
    op.create_index("ix_conversation_events_created_at", "conversation_events", ["created_at"])

    # -------------------------------------------------------------------------
    # E. Intelligence Extraction (Tables 16-18)
    # -------------------------------------------------------------------------
    op.create_table(
        "indicators",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("indicator_type", sa.String(length=48), nullable=False),
        sa.Column("normalized_value", sa.String(length=320), nullable=False),
        sa.Column("display_value", sa.String(length=320), nullable=False),
        sa.Column(
            "classification", sa.String(length=32), nullable=False, server_default="ai_inference"
        ),
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column(
            "verification_status",
            sa.String(length=32),
            nullable=False,
            server_default="unverified",
        ),
        sa.Column("extracted_by_agent", sa.String(length=100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.CheckConstraint(
            "indicator_type IN ('name', 'alias', 'phone', 'email', 'username', 'upi_id', "
            "'payment_id', 'wallet_address', 'website', 'domain', 'claimed_location', "
            "'associated_account', 'other')",
            name="ck_indicators_type_valid",
        ),
        sa.CheckConstraint(
            "classification IN ('directly_observed', 'unverified_claim', 'ai_inference')",
            name="ck_indicators_classification_valid",
        ),
        sa.CheckConstraint(
            "verification_status IN ('unverified', 'corroborated', 'verified', "
            "'disputed', 'rejected')",
            name="ck_indicators_verification_status_valid",
        ),
        sa.CheckConstraint(
            "confidence_score >= 0.0 AND confidence_score <= 1.0",
            name="ck_indicators_confidence_range",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "case_id", name="uq_indicators_id_case_id"),
    )
    op.create_index("ix_indicators_case_id", "indicators", ["case_id"])
    op.create_index(
        "ix_indicators_type_normalized", "indicators", ["indicator_type", "normalized_value"]
    )
    op.create_index("ix_indicators_case_type", "indicators", ["case_id", "indicator_type"])
    op.create_index("ix_indicators_created_at", "indicators", ["created_at"])

    op.create_table(
        "indicator_sources",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("indicator_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("message_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_excerpt", sa.Text(), nullable=False),
        sa.Column("extraction_method", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.ForeignKeyConstraint(["indicator_id"], ["indicators.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["message_id"], ["messages.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("indicator_id", "message_id", name="uq_indicator_sources_pair"),
    )
    op.create_index("ix_indicator_sources_indicator_id", "indicator_sources", ["indicator_id"])
    op.create_index("ix_indicator_sources_message_id", "indicator_sources", ["message_id"])
    op.create_index("ix_indicator_sources_created_at", "indicator_sources", ["created_at"])

    op.create_table(
        "indicator_tags",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("indicator_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tag", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["indicator_id"], ["indicators.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("indicator_id", "tag", name="uq_indicator_tags_indicator_tag"),
    )
    op.create_index("ix_indicator_tags_tag", "indicator_tags", ["tag"])

    # -------------------------------------------------------------------------
    # F. Intelligence Correlation (Tables 19-20) - Composite FK cross-case guard
    # -------------------------------------------------------------------------
    op.create_table(
        "correlation_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("agent_version", sa.String(length=64), nullable=False),
        sa.Column(
            "execution_status", sa.String(length=32), nullable=False, server_default="queued"
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("result_summary", json_type, nullable=False),
        sa.CheckConstraint(
            "execution_status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled')",
            name="ck_correlation_runs_status_valid",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_correlation_runs_case_started", "correlation_runs", ["case_id", "started_at"]
    )

    op.create_table(
        "relationships",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_indicator_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("target_indicator_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("relationship_type", sa.String(length=80), nullable=False),
        sa.Column("match_type", sa.String(length=32), nullable=False),
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("explanation", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "review_status",
            sa.String(length=32),
            nullable=False,
            server_default="pending_review",
        ),
        sa.Column("created_by_agent", sa.String(length=100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.CheckConstraint(
            "source_indicator_id <> target_indicator_id",
            name="ck_relationships_no_self_loop",
        ),
        sa.CheckConstraint(
            "match_type IN ('exact', 'normalized_exact', 'possible_similarity', 'contradictory')",
            name="ck_relationships_match_type_valid",
        ),
        sa.CheckConstraint(
            "review_status IN ('pending_review', 'approved', 'rejected', 'needs_revision')",
            name="ck_relationships_review_status_valid",
        ),
        sa.CheckConstraint(
            "confidence_score >= 0.0 AND confidence_score <= 1.0",
            name="ck_relationships_confidence_range",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["source_indicator_id", "case_id"],
            ["indicators.id", "indicators.case_id"],
            ondelete="RESTRICT",
            name="fk_relationships_source_same_case",
        ),
        sa.ForeignKeyConstraint(
            ["target_indicator_id", "case_id"],
            ["indicators.id", "indicators.case_id"],
            ondelete="RESTRICT",
            name="fk_relationships_target_same_case",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "case_id",
            "source_indicator_id",
            "target_indicator_id",
            "relationship_type",
            name="uq_relationships_case_pair_type",
        ),
    )
    op.create_index("ix_relationships_case_id", "relationships", ["case_id"])
    op.create_index("ix_relationships_source_indicator", "relationships", ["source_indicator_id"])
    op.create_index("ix_relationships_target_indicator", "relationships", ["target_indicator_id"])
    op.create_index("ix_relationships_created_at", "relationships", ["created_at"])

    # -------------------------------------------------------------------------
    # G. Suspect / Account Profiles (Tables 21-22)
    # -------------------------------------------------------------------------
    op.create_table(
        "profiles",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("profile_type", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column(
            "verification_status",
            sa.String(length=32),
            nullable=False,
            server_default="unverified",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.CheckConstraint(
            "verification_status IN ('unverified', 'corroborated', 'verified', "
            "'disputed', 'rejected')",
            name="ck_profiles_verification_status_valid",
        ),
        sa.CheckConstraint(
            "confidence_score >= 0.0 AND confidence_score <= 1.0",
            name="ck_profiles_confidence_range",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_profiles_case_id", "profiles", ["case_id"])
    op.create_index("ix_profiles_created_at", "profiles", ["created_at"])

    op.create_table(
        "profile_indicators",
        sa.Column("profile_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("indicator_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "association_status",
            sa.String(length=32),
            nullable=False,
            server_default="pending_review",
        ),
        sa.Column("linked_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("linked_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.CheckConstraint(
            "association_status IN ('pending_review', 'approved', 'rejected', 'needs_revision')",
            name="ck_profile_indicators_status_valid",
        ),
        sa.ForeignKeyConstraint(["indicator_id"], ["indicators.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["linked_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["profile_id"], ["profiles.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("profile_id", "indicator_id"),
    )
    op.create_index("ix_profile_indicators_indicator_id", "profile_indicators", ["indicator_id"])

    # -------------------------------------------------------------------------
    # H. AI Agent Management (Tables 23-24)
    # -------------------------------------------------------------------------
    op.create_table(
        "agent_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("conversation_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("agent_name", sa.String(length=100), nullable=False),
        sa.Column("agent_version", sa.String(length=64), nullable=False),
        sa.Column(
            "execution_status", sa.String(length=32), nullable=False, server_default="queued"
        ),
        sa.Column("input_reference", sa.String(length=255), nullable=True),
        sa.Column("output_data", json_type, nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "execution_status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled')",
            name="ck_agent_runs_status_valid",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agent_runs_case_id", "agent_runs", ["case_id"])
    op.create_index("ix_agent_runs_conversation_id", "agent_runs", ["conversation_id"])
    op.create_index("ix_agent_runs_started_at", "agent_runs", ["started_at"])

    op.create_table(
        "ai_decisions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("agent_run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("decision_type", sa.String(length=80), nullable=False),
        sa.Column("decision_summary", sa.Text(), nullable=False),
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("requires_review", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "review_status",
            sa.String(length=32),
            nullable=False,
            server_default="pending_review",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.CheckConstraint(
            "confidence_score >= 0.0 AND confidence_score <= 1.0",
            name="ck_ai_decisions_confidence_range",
        ),
        sa.CheckConstraint(
            "review_status IN ('pending_review', 'approved', 'rejected', 'needs_revision')",
            name="ck_ai_decisions_review_status_valid",
        ),
        sa.ForeignKeyConstraint(["agent_run_id"], ["agent_runs.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_decisions_agent_run_id", "ai_decisions", ["agent_run_id"])
    op.create_index("ix_ai_decisions_review_status", "ai_decisions", ["review_status"])
    op.create_index("ix_ai_decisions_created_at", "ai_decisions", ["created_at"])

    # -------------------------------------------------------------------------
    # I. Evidence Management (Tables 25-26)
    # -------------------------------------------------------------------------
    op.create_table(
        "evidence",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("message_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("evidence_type", sa.String(length=64), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("storage_location", sa.String(length=512), nullable=False),
        sa.Column("mime_type", sa.String(length=128), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("collected_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column(
            "collected_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False
        ),
        sa.Column(
            "integrity_status", sa.String(length=32), nullable=False, server_default="recorded"
        ),
        sa.CheckConstraint("file_size >= 0", name="ck_evidence_file_size_non_negative"),
        sa.CheckConstraint("length(sha256_hash) = 64", name="ck_evidence_sha256_length"),
        sa.CheckConstraint(
            "integrity_status IN ('recorded', 'verified', 'mismatch', 'unavailable')",
            name="ck_evidence_integrity_status_valid",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["collected_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["message_id"], ["messages.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_evidence_case_id", "evidence", ["case_id"])
    op.create_index("ix_evidence_message_id", "evidence", ["message_id"])
    op.create_index("ix_evidence_sha256_hash", "evidence", ["sha256_hash"])
    op.create_index("ix_evidence_collected_at", "evidence", ["collected_at"])

    op.create_table(
        "evidence_verifications",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("evidence_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "verification_method", sa.String(length=64), nullable=False, server_default="sha256"
        ),
        sa.Column("expected_hash", sa.String(length=64), nullable=False),
        sa.Column("calculated_hash", sa.String(length=64), nullable=False),
        sa.Column("verification_result", sa.String(length=32), nullable=False),
        sa.Column("verified_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column(
            "verified_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False
        ),
        sa.CheckConstraint("length(expected_hash) = 64", name="ck_ev_verif_expected_len"),
        sa.CheckConstraint("length(calculated_hash) = 64", name="ck_ev_verif_calc_len"),
        sa.CheckConstraint(
            "verification_result IN ('match', 'mismatch', 'error')",
            name="ck_ev_verif_result_valid",
        ),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["verified_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_evidence_verifications_evidence_id", "evidence_verifications", ["evidence_id"]
    )
    op.create_index(
        "ix_evidence_verifications_verified_at", "evidence_verifications", ["verified_at"]
    )

    # -------------------------------------------------------------------------
    # J. Approval & Investigator Control (Tables 27-28)
    # -------------------------------------------------------------------------
    op.create_table(
        "approvals",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("conversation_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("relationship_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("requested_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("approval_type", sa.String(length=80), nullable=False),
        sa.Column(
            "approval_status",
            sa.String(length=32),
            nullable=False,
            server_default="pending_review",
        ),
        sa.Column("review_comment", sa.Text(), nullable=True),
        sa.Column(
            "requested_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "approval_status IN ('pending_review', 'approved', 'rejected', 'cancelled')",
            name="ck_approvals_status_valid",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["relationship_id"], ["relationships.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_approvals_case_id", "approvals", ["case_id"])
    op.create_index("ix_approvals_conversation_id", "approvals", ["conversation_id"])
    op.create_index(
        "ix_approvals_status_requested", "approvals", ["approval_status", "requested_at"]
    )

    op.create_table(
        "engagement_controls",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("conversation_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "control_status",
            sa.String(length=32),
            nullable=False,
            server_default="pending_review",
        ),
        sa.Column("approved_scope", json_type, nullable=False),
        sa.Column("approved_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("paused_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("stopped_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.CheckConstraint(
            "control_status IN ('pending_review', 'approved', 'rejected', 'paused', 'stopped')",
            name="ck_engagement_controls_status_valid",
        ),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["paused_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["stopped_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("conversation_id", name="uq_engagement_controls_conversation"),
    )
    op.create_index("ix_engagement_controls_status", "engagement_controls", ["control_status"])

    # -------------------------------------------------------------------------
    # K. Audit extension + Reporting & Notifications (Tables 29-31)
    # -------------------------------------------------------------------------
    with op.batch_alter_table("audit_logs") as batch_op:
        batch_op.add_column(sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=True))
        batch_op.create_foreign_key(
            "fk_audit_logs_case_id",
            "cases",
            ["case_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_index("ix_audit_logs_case_id", ["case_id"])
        batch_op.create_index("ix_audit_logs_case_created", ["case_id", "created_at"])

    op.create_table(
        "reports",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("generated_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("report_type", sa.String(length=48), nullable=False),
        sa.Column("report_status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("storage_location", sa.String(length=512), nullable=True),
        sa.Column("sha256_hash", sa.String(length=64), nullable=True),
        sa.Column(
            "generated_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False
        ),
        sa.CheckConstraint(
            "report_status IN ('queued', 'generating', 'ready', 'failed', 'archived')",
            name="ck_reports_status_valid",
        ),
        sa.CheckConstraint(
            "sha256_hash IS NULL OR length(sha256_hash) = 64",
            name="ck_reports_sha256_length",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["generated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_reports_case_generated", "reports", ["case_id", "generated_at"])
    op.create_index("ix_reports_generated_by", "reports", ["generated_by"])

    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("notification_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_notifications_user_unread_created",
        "notifications",
        ["user_id", "is_read", "created_at"],
    )
    op.create_index("ix_notifications_case_id", "notifications", ["case_id"])


def downgrade() -> None:
    op.drop_table("notifications")
    op.drop_table("reports")

    with op.batch_alter_table("audit_logs") as batch_op:
        batch_op.drop_index("ix_audit_logs_case_created")
        batch_op.drop_index("ix_audit_logs_case_id")
        batch_op.drop_constraint("fk_audit_logs_case_id", type_="foreignkey")
        batch_op.drop_column("case_id")

    op.drop_table("engagement_controls")
    op.drop_table("approvals")
    op.drop_table("evidence_verifications")
    op.drop_table("evidence")
    op.drop_table("ai_decisions")
    op.drop_table("agent_runs")
    op.drop_table("profile_indicators")
    op.drop_table("profiles")
    op.drop_table("relationships")
    op.drop_table("correlation_runs")
    op.drop_table("indicator_tags")
    op.drop_table("indicator_sources")
    op.drop_table("indicators")
    op.drop_table("conversation_events")
    op.drop_table("messages")
    op.drop_table("conversations")
    op.drop_table("connector_events")
    op.drop_table("connected_accounts")
    op.drop_table("platforms")
    op.drop_table("case_status_history")
    op.drop_table("case_notes")
    op.drop_table("case_members")
    op.drop_table("cases")

    with op.batch_alter_table("user_roles") as batch_op:
        batch_op.drop_index("ix_user_roles_assigned_by")
        batch_op.drop_constraint("fk_user_roles_assigned_by", type_="foreignkey")
        batch_op.drop_column("assigned_by")

    op.drop_table("role_permissions")
    op.drop_table("permissions")
