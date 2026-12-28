"""Repositories for conversations, preserved messages, and conversation events."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.conversation import Conversation, ConversationEvent, Message


class ConversationRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, conversation_id: uuid.UUID) -> Conversation | None:
        return self._db.get(Conversation, conversation_id)

    def list_by_case(
        self, *, case_id: uuid.UUID, page: int = 1, page_size: int = 20
    ) -> tuple[list[Conversation], int]:
        total = (
            self._db.scalar(
                select(func.count())
                .select_from(Conversation)
                .where(Conversation.case_id == case_id)
            )
            or 0
        )
        stmt = (
            select(Conversation)
            .where(Conversation.case_id == case_id)
            .order_by(Conversation.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(self._db.scalars(stmt).all()), int(total)

    def add(self, conversation: Conversation) -> Conversation:
        self._db.add(conversation)
        self._db.flush()
        return conversation

    def add_event(self, event: ConversationEvent) -> ConversationEvent:
        self._db.add(event)
        self._db.flush()
        return event


class MessageRepository:
    """Append-oriented message repository preserving original source records."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, message_id: uuid.UUID) -> Message | None:
        return self._db.get(Message, message_id)

    def list_by_conversation(
        self, *, conversation_id: uuid.UUID, page: int = 1, page_size: int = 50
    ) -> tuple[list[Message], int]:
        total = (
            self._db.scalar(
                select(func.count())
                .select_from(Message)
                .where(Message.conversation_id == conversation_id)
            )
            or 0
        )
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.sent_at.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(self._db.scalars(stmt).all()), int(total)

    def add(self, message: Message) -> Message:
        self._db.add(message)
        self._db.flush()
        return message
