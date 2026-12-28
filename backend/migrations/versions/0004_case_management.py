"""Enterprise case management schema extensions, history, tags, activity, and counters.

Adds 6 tables (`case_reference_counters`, `case_note_revisions`,
`case_assignment_history`, `case_tags`, `case_tag_links`, `case_activities`)
and extends `cases`, `case_members`, `case_notes`, and `case_status_history`.

Revision ID: 0004_case_management
Revises: 0003_auth_sessions_and_security
Create Date: 2026-12-23
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_case_management"
down_revision: str | None = "0003_auth_sessions_and_security"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _json_type() -> sa.JSON:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def _now() -> sa.TextClause:
    return sa.text("CURRENT_TIMESTAMP")


_CASE_STATUS_CHECK = (
    "status IN ('draft', 'open', 'under_investigation', 'pending_review', "
    "'on_hold', 'closed', 'archived', 'authorized', 'active', 'paused', 'under_review')"
)
_HISTORY_STATUS_CHECK = (
    "new_status IN ('draft', 'open', 'under_investigation', 'pending_review', "
    "'on_hold', 'closed', 'archived', 'authorized', 'active', 'paused', 'under_review')"
)


def upgrade() -> None:
    json_type = _json_type()

    # 1. Atomic per-year reference counter table
    op.create_table(
        "case_reference_counters",
        sa.Column("year", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("last_sequence", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.PrimaryKeyConstraint("year"),
    )

    # 2. Extend cases table with severity, lifecycle timestamps, closure_reason, version
    with op.batch_alter_table("cases") as batch_op:
        batch_op.add_column(
            sa.Column("severity", sa.String(length=24), nullable=False, server_default="medium")
        )
        batch_op.add_column(sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("closure_reason", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("version", sa.Integer(), nullable=False, server_default="1")
        )
        batch_op.drop_constraint("ck_cases_status_valid", type_="check")
        batch_op.create_check_constraint("ck_cases_status_valid", _CASE_STATUS_CHECK)
        batch_op.create_check_constraint(
            "ck_cases_severity_valid",
            "severity IN ('informational', 'low', 'medium', 'high', 'critical')",
        )
        batch_op.create_check_constraint("ck_cases_version_positive", "version >= 1")
        batch_op.create_index("ix_cases_severity", ["severity"])

    # 3. Extend case_members with member_role, removed_at, is_active, partial unique index
    with op.batch_alter_table("case_members") as batch_op:
        batch_op.add_column(
            sa.Column(
                "member_role",
                sa.String(length=32),
                nullable=False,
                server_default="observer",
            )
        )
        batch_op.add_column(sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true())
        )
        batch_op.drop_constraint("uq_case_members_case_user", type_="unique")
        batch_op.create_check_constraint(
            "ck_case_members_member_role_valid",
            "member_role IN ('case_owner', 'lead_investigator', 'investigator', "
            "'reviewer', 'observer')",
        )
        batch_op.create_index("ix_case_members_case_active", ["case_id", "is_active"])

    op.create_index(
        "uq_case_members_active_case_user",
        "case_members",
        ["case_id", "user_id"],
        unique=True,
        postgresql_where=sa.text("is_active = true"),
        sqlite_where=sa.text("is_active = 1"),
    )

    # 4. Extend case_notes & add immutable revisions table
    with op.batch_alter_table("case_notes") as batch_op:
        batch_op.add_column(
            sa.Column("note_type", sa.String(length=40), nullable=False, server_default="general")
        )
        batch_op.add_column(
            sa.Column("is_internal", sa.Boolean(), nullable=False, server_default=sa.true())
        )
        batch_op.add_column(sa.Column("edited_by", sa.Uuid(as_uuid=True), nullable=True))
        batch_op.add_column(
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.create_foreign_key(
            "fk_case_notes_edited_by",
            "users",
            ["edited_by"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_check_constraint(
            "ck_case_notes_type_valid",
            "note_type IN ('general', 'investigation_update', 'observation', "
            "'hypothesis', 'review_comment', 'decision')",
        )

    op.create_table(
        "case_note_revisions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("note_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("previous_content", sa.Text(), nullable=False),
        sa.Column("edited_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("edited_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.ForeignKeyConstraint(["edited_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["note_id"], ["case_notes.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_case_note_revisions_note_edited", "case_note_revisions", ["note_id", "edited_at"]
    )

    # 5. Update case_status_history CHECK constraint to include Prompt 04 lifecycle statuses
    with op.batch_alter_table("case_status_history") as batch_op:
        batch_op.drop_constraint("ck_case_status_history_new_status_valid", type_="check")
        batch_op.create_check_constraint(
            "ck_case_status_history_new_status_valid", _HISTORY_STATUS_CHECK
        )

    # 6. Assignment history table
    op.create_table(
        "case_assignment_history",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("previous_assignee_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("new_assignee_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("assigned_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "assigned_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["assigned_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["new_assignee_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["previous_assignee_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_case_assignment_history_case_time",
        "case_assignment_history",
        ["case_id", "assigned_at"],
    )

    # 7. Normalized tags and many-to-many link table
    op.create_table(
        "case_tags",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_case_tags_name"),
    )
    op.create_index("ix_case_tags_name", "case_tags", ["name"])

    op.create_table(
        "case_tag_links",
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tag_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("added_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("added_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.ForeignKeyConstraint(["added_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["tag_id"], ["case_tags.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("case_id", "tag_id"),
    )
    op.create_index("ix_case_tag_links_tag_id", "case_tag_links", ["tag_id"])

    # 8. Case operational activity timeline
    op.create_table(
        "case_activities",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("activity_type", sa.String(length=80), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("metadata_json", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_case_activities_case_created", "case_activities", ["case_id", "created_at"]
    )
    op.create_index("ix_case_activities_type", "case_activities", ["activity_type"])


def downgrade() -> None:
    op.drop_table("case_activities")
    op.drop_table("case_tag_links")
    op.drop_table("case_tags")
    op.drop_table("case_assignment_history")

    with op.batch_alter_table("case_status_history") as batch_op:
        batch_op.drop_constraint("ck_case_status_history_new_status_valid", type_="check")
        batch_op.create_check_constraint(
            "ck_case_status_history_new_status_valid",
            "new_status IN ('draft', 'authorized', 'active', 'paused', "
            "'under_review', 'closed', 'archived')",
        )

    op.drop_table("case_note_revisions")
    with op.batch_alter_table("case_notes") as batch_op:
        batch_op.drop_constraint("ck_case_notes_type_valid", type_="check")
        batch_op.drop_constraint("fk_case_notes_edited_by", type_="foreignkey")
        batch_op.drop_column("is_deleted")
        batch_op.drop_column("edited_by")
        batch_op.drop_column("is_internal")
        batch_op.drop_column("note_type")

    op.drop_index("uq_case_members_active_case_user", table_name="case_members")
    with op.batch_alter_table("case_members") as batch_op:
        batch_op.drop_index("ix_case_members_case_active")
        batch_op.drop_constraint("ck_case_members_member_role_valid", type_="check")
        batch_op.create_unique_constraint("uq_case_members_case_user", ["case_id", "user_id"])
        batch_op.drop_column("is_active")
        batch_op.drop_column("removed_at")
        batch_op.drop_column("member_role")

    with op.batch_alter_table("cases") as batch_op:
        batch_op.drop_index("ix_cases_severity")
        batch_op.drop_constraint("ck_cases_version_positive", type_="check")
        batch_op.drop_constraint("ck_cases_severity_valid", type_="check")
        batch_op.drop_constraint("ck_cases_status_valid", type_="check")
        batch_op.create_check_constraint(
            "ck_cases_status_valid",
            "status IN ('draft', 'authorized', 'active', 'paused', "
            "'under_review', 'closed', 'archived')",
        )
        batch_op.drop_column("version")
        batch_op.drop_column("closure_reason")
        batch_op.drop_column("archived_at")
        batch_op.drop_column("opened_at")
        batch_op.drop_column("severity")

    op.drop_table("case_reference_counters")
