"""PostgreSQL BYTEA storage table for bounded evidence & report artifacts (Neon-safe)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Integer, LargeBinary, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class StorageObject(Base):
    """Immutable binary object persisted in PostgreSQL for ephemeral-disk hosts (Render)."""

    __tablename__ = "storage_objects"
    __table_args__ = (
        CheckConstraint("size_bytes > 0", name="ck_storage_objects_size_positive"),
        CheckConstraint("length(sha256_hash) = 64", name="ck_storage_objects_sha256_len"),
    )

    storage_key: Mapped[str] = mapped_column(String(128), primary_key=True, nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
