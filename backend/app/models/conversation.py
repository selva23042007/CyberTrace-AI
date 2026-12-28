"""Conversation, immutable message, and conversation event models (Tables 13-15)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, JsonVariant, UUIDPrimaryKeyMixin
from app.models.enums import ConversationStatus, SenderType, sql_in_values


class Conversation(Base, UUIDPrimaryKeyMixin):
    """Controlled conversation thread linked to a case and authorized sandbox account."""

    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint(
            "connected_account_id",
            "external_conversation_id",
            name="uq_conversations_account_external",
        ),
        UniqueConstraint("id", "case_id", name="uq_conversations_id_case_id"),
        CheckConstraint(
            f"conversation_status IN ({sql_in_values(ConversationStatus)})",
            name="ck_conversations_status_valid",
        ),
        Index("ix_conversations_case_id", "case_id"),
        Index("ix_conversations_account_id", "connected_account_id"),
        Index("ix_conversations_created_at", "created_at"),
    )

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    connected_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("connected_accounts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    external_conversation_id: Mapped[str] = mapped_column(String(160), nullable=False)
    conversation_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ConversationStatus.OPEN.value
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_message_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    messages: Mapped[list[Message]] = relationship("Message", back_populates="conversation")
    events: Mapped[list[ConversationEvent]] = relationship(
        "ConversationEvent", back_populates="conversation"
    )


class Message(Base, UUIDPrimaryKeyMixin):
    """Original preserved message record (never overwritten by AI outputs)."""

    __tablename__ = "messages"
    __table_args__ = (
        UniqueConstraint(
            "conversation_id",
            "external_message_id",
            name="uq_messages_conversation_external",
        ),
        CheckConstraint(
            f"sender_type IN ({sql_in_values(SenderType)})",
            name="ck_messages_sender_type_valid",
        ),
        Index("ix_messages_conversation_sent", "conversation_id", "sent_at"),
        Index("ix_messages_received_at", "received_at"),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conversations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    external_message_id: Mapped[str] = mapped_column(String(160), nullable=False)
    sender_type: Mapped[str] = mapped_column(String(32), nullable=False)
    sender_external_id: Mapped[str | None] = mapped_column(String(160), nullable=True)
    message_content: Mapped[str] = mapped_column(Text, nullable=False)
    message_type: Mapped[str] = mapped_column(String(32), nullable=False, default="text")
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    source_metadata: Mapped[dict[str, Any]] = mapped_column(
        JsonVariant, nullable=False, default=dict
    )

    conversation: Mapped[Conversation] = relationship("Conversation", back_populates="messages")


class ConversationEvent(Base, UUIDPrimaryKeyMixin):
    """Lifecycle and operator-control event attached to a conversation."""

    __tablename__ = "conversation_events"
    __table_args__ = (
        Index("ix_conversation_events_conversation_created", "conversation_id", "created_at"),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("conversations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    conversation: Mapped[Conversation] = relationship("Conversation", back_populates="events")
