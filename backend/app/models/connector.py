"""Platform and authorized sandbox connector models (Tables 10-12)."""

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
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, JsonVariant, UUIDPrimaryKeyMixin
from app.models.enums import ConnectionStatus, ProcessingStatus, sql_in_values


class Platform(Base, UUIDPrimaryKeyMixin):
    """Registry of supported authorized/sandbox platforms (no credentials stored)."""

    __tablename__ = "platforms"
    __table_args__ = (UniqueConstraint("platform_name", name="uq_platforms_name"),)

    platform_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    platform_type: Mapped[str] = mapped_column(String(64), nullable=False)
    integration_method: Mapped[str] = mapped_column(String(64), nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    connected_accounts: Mapped[list[ConnectedAccount]] = relationship(
        "ConnectedAccount", back_populates="platform"
    )


class ConnectedAccount(Base, UUIDPrimaryKeyMixin):
    """Authorized sandbox account bound to a registered platform."""

    __tablename__ = "connected_accounts"
    __table_args__ = (
        UniqueConstraint(
            "platform_id",
            "external_account_id",
            name="uq_connected_accounts_platform_external",
        ),
        CheckConstraint(
            f"connection_status IN ({sql_in_values(ConnectionStatus)})",
            name="ck_connected_accounts_status_valid",
        ),
        Index("ix_connected_accounts_platform_id", "platform_id"),
    )

    platform_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("platforms.id", ondelete="RESTRICT"),
        nullable=False,
    )
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    external_account_id: Mapped[str] = mapped_column(String(160), nullable=False)
    connection_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ConnectionStatus.UNCONFIGURED.value
    )
    last_connected_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    platform: Mapped[Platform] = relationship("Platform", back_populates="connected_accounts")
    connector_events: Mapped[list[ConnectorEvent]] = relationship(
        "ConnectorEvent", back_populates="connected_account"
    )


class ConnectorEvent(Base, UUIDPrimaryKeyMixin):
    """Raw event envelope received from an authorized sandbox connector."""

    __tablename__ = "connector_events"
    __table_args__ = (
        UniqueConstraint(
            "connected_account_id",
            "external_event_id",
            name="uq_connector_events_account_external",
        ),
        CheckConstraint(
            f"processing_status IN ({sql_in_values(ProcessingStatus)})",
            name="ck_connector_events_status_valid",
        ),
        Index("ix_connector_events_account_received", "connected_account_id", "received_at"),
        Index("ix_connector_events_processing_status", "processing_status"),
    )

    connected_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("connected_accounts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    external_event_id: Mapped[str] = mapped_column(String(160), nullable=False)
    event_payload: Mapped[dict[str, Any]] = mapped_column(
        JsonVariant, nullable=False, default=dict
    )
    processing_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ProcessingStatus.PENDING.value
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    connected_account: Mapped[ConnectedAccount] = relationship(
        "ConnectedAccount", back_populates="connector_events"
    )
