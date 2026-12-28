"""Add PostgreSQL BYTEA storage_objects table for free-tier persistent artifacts.

Revision ID: 0007_postgres_storage_objects
Revises: 0006_website_intelligence
Create Date: 2026-12-27
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0007_postgres_storage_objects"
down_revision = "0006_website_intelligence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "storage_objects",
        sa.Column("storage_key", sa.String(128), primary_key=True, nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256_hash", sa.String(64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("size_bytes > 0", name="ck_storage_objects_size_positive"),
        sa.CheckConstraint("length(sha256_hash) = 64", name="ck_storage_objects_sha256_len"),
    )


def downgrade() -> None:
    op.drop_table("storage_objects")
