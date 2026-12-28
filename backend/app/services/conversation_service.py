"""Conversation management, preserved messages, and investigator lifecycle controls."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models.connector import ConnectedAccount
from app.models.conversation import Conversation, ConversationEvent, Message
from app.models.enums import ConversationStatus, SenderType
from app.repositories.case_repository import CaseRepository
from app.repositories.conversation_repository import ConversationRepository, MessageRepository
from app.services.audit_service import AuditService

# Investigator-controlled conversation lifecycle transitions.
# Stopped (`closed`) and `archived` conversations cannot be resumed automatically.
ALLOWED_CONVERSATION_TRANSITIONS: dict[ConversationStatus, frozenset[ConversationStatus]] = {
    ConversationStatus.OPEN: frozenset(
        {
            ConversationStatus.PAUSED,
            ConversationStatus.AWAITING_REVIEW,
            ConversationStatus.CLOSED,
        }
    ),
    ConversationStatus.PAUSED: frozenset(
        {ConversationStatus.OPEN, ConversationStatus.CLOSED}
    ),
    ConversationStatus.AWAITING_REVIEW: frozenset(
        {ConversationStatus.OPEN, ConversationStatus.PAUSED, ConversationStatus.CLOSED}
    ),
    ConversationStatus.CLOSED: frozenset({ConversationStatus.ARCHIVED}),
    ConversationStatus.ARCHIVED: frozenset(),
}


class ConversationService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._cases = CaseRepository(db)
        self._conversations = ConversationRepository(db)
        self._messages = MessageRepository(db)
        self._audit = AuditService(db)

    def create_conversation(
        self,
        *,
        case_id: uuid.UUID,
        connected_account_id: uuid.UUID,
        external_conversation_id: str,
        actor_id: uuid.UUID | None = None,
        ip_address: str | None = None,
    ) -> Conversation:
        if self._cases.get_by_id(case_id) is None:
            raise NotFoundError("Case not found.")
        if self._db.get(ConnectedAccount, connected_account_id) is None:
            raise NotFoundError("Connected sandbox account not found.")

        conversation = Conversation(
            case_id=case_id,
            connected_account_id=connected_account_id,
            external_conversation_id=external_conversation_id.strip(),
            conversation_status=ConversationStatus.OPEN.value,
        )
        try:
            self._conversations.add(conversation)
            self._conversations.add_event(
                ConversationEvent(
                    conversation_id=conversation.id,
                    event_type="conversation.created",
                    description="Authorized sandbox conversation initialized.",
                    actor_id=actor_id,
                )
            )
            self._audit.record(
                action="conversations.create",
                actor_user_id=actor_id,
                case_id=case_id,
                resource_type="conversation",
                resource_id=str(conversation.id),
                ip_address=ip_address,
            )
            self._db.commit()
        except IntegrityError as exc:
            self._db.rollback()
            raise ConflictError(
                "Conversation already exists for this connected account or invalid reference."
            ) from exc
        self._db.refresh(conversation)
        return conversation

    def get_conversation(self, conversation_id: uuid.UUID) -> Conversation:
        conv = self._conversations.get_by_id(conversation_id)
        if conv is None:
            raise NotFoundError("Conversation not found.")
        return conv

    def list_by_case(
        self, *, case_id: uuid.UUID, page: int = 1, page_size: int = 20
    ) -> tuple[list[Conversation], int]:
        return self._conversations.list_by_case(
            case_id=case_id, page=page, page_size=page_size
        )

    def transition_status(
        self,
        *,
        conversation_id: uuid.UUID,
        target_status: ConversationStatus,
        actor_id: uuid.UUID,
        reason: str = "",
        audit_action: str = "conversations.status_change",
        ip_address: str | None = None,
    ) -> Conversation:
        conv = self.get_conversation(conversation_id)
        current = ConversationStatus(conv.conversation_status)
        allowed = ALLOWED_CONVERSATION_TRANSITIONS.get(current, frozenset())
        if target_status not in allowed:
            raise ConflictError(
                f"Invalid conversation transition from '{current.value}' "
                f"to '{target_status.value}'."
            )

        conv.conversation_status = target_status.value
        self._conversations.add_event(
            ConversationEvent(
                conversation_id=conv.id,
                event_type=audit_action,
                description=reason.strip()
                or f"Conversation transitioned {current.value} -> {target_status.value}.",
                actor_id=actor_id,
            )
        )
        self._audit.record(
            action=audit_action,
            actor_user_id=actor_id,
            case_id=conv.case_id,
            resource_type="conversation",
            resource_id=str(conv.id),
            ip_address=ip_address,
            metadata={
                "previous_status": current.value,
                "new_status": target_status.value,
            },
        )
        self._db.commit()
        self._db.refresh(conv)
        return conv

    def append_message(
        self,
        *,
        conversation_id: uuid.UUID,
        external_message_id: str,
        sender_type: SenderType,
        message_content: str,
        sent_at: datetime,
        sender_external_id: str | None = None,
        message_type: str = "text",
        source_metadata: dict[str, Any] | None = None,
        actor_id: uuid.UUID | None = None,
        ip_address: str | None = None,
    ) -> Message:
        conversation = self.get_conversation(conversation_id)
        if conversation.conversation_status in {
            ConversationStatus.CLOSED.value,
            ConversationStatus.ARCHIVED.value,
        }:
            raise ConflictError("Cannot append messages to a stopped or archived conversation.")

        normalized_sent_at = (
            sent_at.replace(tzinfo=UTC) if sent_at.tzinfo is None else sent_at.astimezone(UTC)
        )
        message = Message(
            conversation_id=conversation_id,
            external_message_id=external_message_id.strip(),
            sender_type=sender_type.value,
            sender_external_id=sender_external_id,
            message_content=message_content,
            message_type=message_type,
            sent_at=normalized_sent_at,
            source_metadata=source_metadata or {},
        )
        try:
            self._messages.add(message)
            prev_last = conversation.last_message_at
            if prev_last is not None and prev_last.tzinfo is None:
                prev_last = prev_last.replace(tzinfo=UTC)
            conversation.last_message_at = (
                max(prev_last, normalized_sent_at) if prev_last else normalized_sent_at
            )
            if actor_id is not None:
                self._audit.record(
                    action="messages.create",
                    actor_user_id=actor_id,
                    case_id=conversation.case_id,
                    resource_type="message",
                    resource_id=str(message.id),
                    ip_address=ip_address,
                    metadata={"sender_type": sender_type.value},
                )
            self._db.commit()
        except IntegrityError as exc:
            self._db.rollback()
            raise ConflictError("Duplicate external message ID within conversation.") from exc
        self._db.refresh(message)
        return message

    def get_message(self, message_id: uuid.UUID) -> Message:
        msg = self._messages.get_by_id(message_id)
        if msg is None:
            raise NotFoundError("Message not found.")
        return msg

    def list_messages(
        self, *, conversation_id: uuid.UUID, page: int = 1, page_size: int = 50
    ) -> tuple[list[Message], int]:
        return self._messages.list_by_conversation(
            conversation_id=conversation_id, page=page, page_size=page_size
        )
