"""Connector event ingestion, idempotent persistence, and outbound approval gate."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.connectors.base import PlatformConnector
from app.connectors.registry import get_connector_registry
from app.connectors.schemas import NormalizedMessage, OutboundApprovalState
from app.core.exceptions import ConflictError, NotFoundError
from app.models.audit_log import AuditLog
from app.models.case import Case, CaseMember
from app.models.connector import ConnectedAccount, ConnectorEvent, Platform
from app.models.control import Approval
from app.models.conversation import Conversation, Message
from app.models.enums import (
    ApprovalStatus,
    ConnectionStatus,
    ConversationStatus,
    ProcessingStatus,
    SenderType,
)
from app.services.audit_service import AuditService


class ConnectorService:
    """Bridges connectors to PostgreSQL tables with strict outbound approval enforcement."""

    _logger = logging.getLogger("cybertrace.connectors")

    def __init__(self, db: Session) -> None:
        self._db = db
        self._audit = AuditService(db)

    def get_connector(self, connector_id: str) -> PlatformConnector:
        connector = get_connector_registry().get(connector_id)
        if connector is None:
            raise NotFoundError(f"Connector '{connector_id}' not found.")
        return connector

    def _ensure_platform_and_account(
        self, connector_id: str, external_acct_id: str
    ) -> ConnectedAccount:
        platform = self._db.scalar(
            select(Platform).where(Platform.platform_name == connector_id)
        )
        if platform is None:
            platform = Platform(
                platform_name=connector_id,
                platform_type=(
                    "sandbox_messaging" if connector_id == "synthetic" else "official_api"
                ),
                integration_method="webhook_api",
                is_enabled=True,
            )
            self._db.add(platform)
            self._db.flush()

        account = self._db.scalar(
            select(ConnectedAccount).where(
                ConnectedAccount.platform_id == platform.id,
                ConnectedAccount.external_account_id == external_acct_id,
            )
        )
        if account is None:
            account = ConnectedAccount(
                platform_id=platform.id,
                display_name=f"{connector_id}:{external_acct_id}",
                external_account_id=external_acct_id,
                connection_status=ConnectionStatus.CONNECTED.value,
            )
            self._db.add(account)
            self._db.flush()
        return account

    def record_inbound_event(
        self,
        *,
        connector_id: str,
        external_event_id: str,
        event_type: str,
        payload: dict[str, Any],
        normalized_messages: list[NormalizedMessage],
        external_account_id: str = "default",
    ) -> tuple[ConnectorEvent, bool]:
        """Persist inbound connector event idempotently (returns (event, is_duplicate))."""
        account = self._ensure_platform_and_account(connector_id, external_account_id)
        existing = self._db.scalar(
            select(ConnectorEvent).where(
                ConnectorEvent.connected_account_id == account.id,
                ConnectorEvent.external_event_id == external_event_id,
            )
        )
        if existing is not None:
            return existing, True

        event = ConnectorEvent(
            connected_account_id=account.id,
            event_type=event_type,
            external_event_id=external_event_id,
            event_payload={
                "normalized_count": len(normalized_messages),
                "test_data": any(m.test_data_flag for m in normalized_messages),
                "messages": [
                    {
                        "external_message_id": m.external_message_id,
                        "external_conversation_id": m.external_conversation_id,
                        "message_type": m.message_type,
                        "source_timestamp": m.source_timestamp.isoformat(),
                    }
                    for m in normalized_messages
                ],
            },
            processing_status=ProcessingStatus.PROCESSED.value,
            processed_at=datetime.now(UTC),
        )
        try:
            self._db.add(event)
            self._db.commit()
        except IntegrityError:
            self._db.rollback()
            dup = self._db.scalar(
                select(ConnectorEvent).where(
                    ConnectorEvent.connected_account_id == account.id,
                    ConnectorEvent.external_event_id == external_event_id,
                )
            )
            if dup is not None:
                return dup, True
            raise
        self._db.refresh(event)
        return event, False

    def list_events(
        self,
        *,
        connector_id: str,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[ConnectorEvent], int]:
        platform = self._db.scalar(
            select(Platform).where(Platform.platform_name == connector_id)
        )
        if platform is None:
            return [], 0
        acct_ids = list(
            self._db.scalars(
                select(ConnectedAccount.id).where(ConnectedAccount.platform_id == platform.id)
            ).all()
        )
        if not acct_ids:
            return [], 0
        total = self._db.scalar(
            select(func.count(ConnectorEvent.id)).where(
                ConnectorEvent.connected_account_id.in_(acct_ids)
            )
        ) or 0
        rows = list(
            self._db.scalars(
                select(ConnectorEvent)
                .where(ConnectorEvent.connected_account_id.in_(acct_ids))
                .order_by(ConnectorEvent.received_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        return rows, int(total)

    def _get_message_and_conversation(
        self, message_id: uuid.UUID, *, for_update: bool = False
    ) -> tuple[Message, Conversation]:
        stmt = select(Message).where(Message.id == message_id)
        if for_update:
            stmt = stmt.with_for_update()
        msg = self._db.scalar(stmt)
        if msg is None:
            raise NotFoundError("Message not found.")
        conv = self._db.get(Conversation, msg.conversation_id)
        if conv is None:
            raise NotFoundError("Conversation not found.")
        return msg, conv

    def set_outbound_approval(
        self,
        *,
        message_id: uuid.UUID,
        decision: OutboundApprovalState,
        reviewer_id: uuid.UUID,
        comment: str = "",
        ip_address: str | None = None,
    ) -> Approval:
        msg, conv = self._get_message_and_conversation(message_id, for_update=True)
        if conv.conversation_status in {
            ConversationStatus.CLOSED.value,
            ConversationStatus.ARCHIVED.value,
        }:
            raise ConflictError(
                "Cannot approve or modify outbound messages on a stopped conversation."
            )

        already_sent = self._db.scalar(
            select(AuditLog.id).where(
                AuditLog.case_id == conv.case_id,
                AuditLog.resource_type == "message",
                AuditLog.resource_id == str(msg.id),
                AuditLog.action == "connectors.message.send",
                AuditLog.outcome == "success",
            )
        )
        if already_sent is not None:
            raise ConflictError("Cannot modify approval state for an already-sent message.")

        prior_rejection = self._db.scalar(
            select(Approval.id).where(
                Approval.case_id == conv.case_id,
                Approval.approval_type == f"outbound_message:{msg.id}",
                Approval.approval_status == ApprovalStatus.REJECTED.value,
            )
        )
        if prior_rejection is not None:
            raise ConflictError(
                "This outbound message was permanently rejected and cannot be re-approved."
            )

        approval_status = (
            ApprovalStatus.APPROVED.value
            if decision == OutboundApprovalState.APPROVED
            else ApprovalStatus.REJECTED.value
        )
        approval = Approval(
            case_id=conv.case_id,
            conversation_id=conv.id,
            requested_by=reviewer_id,
            reviewed_by=reviewer_id,
            approval_type=f"outbound_message:{msg.id}",
            approval_status=approval_status,
            review_comment=comment.strip() or None,
            reviewed_at=datetime.now(UTC),
        )
        self._db.add(approval)
        self._audit.record(
            action=f"connectors.message.{decision.value}",
            actor_user_id=reviewer_id,
            case_id=conv.case_id,
            resource_type="message",
            resource_id=str(msg.id),
            ip_address=ip_address,
            metadata={"approval_status": approval_status},
        )
        self._db.commit()
        self._db.refresh(approval)
        self._logger.info(
            "Outbound message approval recorded",
            extra={
                "extra_fields": {
                    "case_id": str(conv.case_id),
                    "message_id": str(msg.id),
                    "approval_status": approval_status,
                }
            },
        )
        return approval

    async def send_approved_message(
        self,
        *,
        message_id: uuid.UUID,
        connector_id: str,
        recipient: str,
        actor_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        msg, conv = self._get_message_and_conversation(message_id, for_update=True)
        if conv.conversation_status in {
            ConversationStatus.CLOSED.value,
            ConversationStatus.ARCHIVED.value,
        }:
            raise ConflictError("Stopped or archived conversations cannot send outbound messages.")

        prior_rejection = self._db.scalar(
            select(Approval.id).where(
                Approval.case_id == conv.case_id,
                Approval.approval_type == f"outbound_message:{msg.id}",
                Approval.approval_status == ApprovalStatus.REJECTED.value,
            )
        )
        if prior_rejection is not None:
            raise ConflictError(
                "Outbound message was rejected and is permanently blocked from sending."
            )

        latest_approval = self._db.scalar(
            select(Approval)
            .where(
                Approval.case_id == conv.case_id,
                Approval.approval_type == f"outbound_message:{msg.id}",
            )
            .order_by(Approval.requested_at.desc())
        )
        if (
            latest_approval is None
            or latest_approval.approval_status != ApprovalStatus.APPROVED.value
        ):
            raise ConflictError(
                "Outbound message requires explicit investigator approval before sending."
            )

        already_sent = self._db.scalar(
            select(AuditLog.id).where(
                AuditLog.case_id == conv.case_id,
                AuditLog.resource_type == "message",
                AuditLog.resource_id == str(msg.id),
                AuditLog.action == "connectors.message.send",
                AuditLog.outcome == "success",
            )
        )
        if already_sent is not None:
            self._logger.warning(
                "Duplicate outbound send prevented",
                extra={
                    "extra_fields": {
                        "case_id": str(conv.case_id),
                        "message_id": str(msg.id),
                        "connector_id": connector_id,
                    }
                },
            )
            raise ConflictError("Outbound message has already been sent (duplicate prevented).")

        connector = self.get_connector(connector_id)
        result = await connector.send_message(recipient=recipient, content=msg.message_content)
        outcome = "success" if result.success else "failure"
        self._audit.record(
            action="connectors.message.send",
            outcome=outcome,
            actor_user_id=actor_id,
            case_id=conv.case_id,
            resource_type="message",
            resource_id=str(msg.id),
            ip_address=ip_address,
            metadata={
                "connector_id": connector_id,
                "simulated": result.simulated,
                "success": result.success,
            },
        )
        self._db.commit()
        self._logger.info(
            "Outbound message send attempted",
            extra={
                "extra_fields": {
                    "case_id": str(conv.case_id),
                    "message_id": str(msg.id),
                    "connector_id": connector_id,
                    "outcome": outcome,
                    "simulated": result.simulated,
                }
            },
        )
        return {
            "message_id": str(msg.id),
            "connector_id": connector_id,
            "state": OutboundApprovalState.SENT.value
            if result.success
            else OutboundApprovalState.FAILED.value,
            "external_message_id": result.external_message_id,
            "simulated": result.simulated,
            "detail": result.detail,
        }

    def list_outbound_queue(
        self,
        *,
        user_id: uuid.UUID,
        can_view_all: bool,
    ) -> dict[str, Any]:
        """List proposed sandbox_agent replies scoped to cases authorized for the user."""
        stmt = (
            select(Message, Conversation, Case)
            .join(Conversation, Message.conversation_id == Conversation.id)
            .join(Case, Conversation.case_id == Case.id)
            .where(Message.sender_type == SenderType.SANDBOX_AGENT.value)
            .order_by(Message.sent_at.desc())
        )
        if not can_view_all:
            member_case_ids = select(CaseMember.case_id).where(
                CaseMember.user_id == user_id,
                CaseMember.is_active.is_(True),
            )
            stmt = stmt.where(
                (Case.created_by == user_id)
                | (Case.assigned_to == user_id)
                | (Case.id.in_(member_case_ids))
            )

        rows = self._db.execute(stmt.limit(100)).all()
        counts = {"pending": 0, "approved": 0, "rejected": 0, "sent": 0}
        items: list[dict[str, Any]] = []

        for msg, conv, case in rows:
            latest_approval = self._db.scalar(
                select(Approval)
                .where(
                    Approval.case_id == case.id,
                    Approval.approval_type == f"outbound_message:{msg.id}",
                )
                .order_by(Approval.requested_at.desc())
            )
            was_sent = (
                self._db.scalar(
                    select(AuditLog.id).where(
                        AuditLog.case_id == case.id,
                        AuditLog.resource_type == "message",
                        AuditLog.resource_id == str(msg.id),
                        AuditLog.action == "connectors.message.send",
                        AuditLog.outcome == "success",
                    )
                )
                is not None
            )
            if was_sent:
                status_val = OutboundApprovalState.SENT.value
            elif latest_approval is None:
                status_val = OutboundApprovalState.PENDING.value
            elif latest_approval.approval_status == ApprovalStatus.APPROVED.value:
                status_val = OutboundApprovalState.APPROVED.value
            elif latest_approval.approval_status == ApprovalStatus.REJECTED.value:
                status_val = OutboundApprovalState.REJECTED.value
            else:
                status_val = OutboundApprovalState.PENDING.value

            counts[status_val] = counts.get(status_val, 0) + 1

            prev_incoming = self._db.scalar(
                select(Message)
                .where(
                    Message.conversation_id == conv.id,
                    Message.sender_type == SenderType.EXTERNAL_PARTICIPANT.value,
                    Message.sent_at <= msg.sent_at,
                )
                .order_by(Message.sent_at.desc())
            )

            items.append(
                {
                    "message_id": str(msg.id),
                    "case_id": str(case.id),
                    "case_reference": case.case_reference,
                    "conversation_id": str(conv.id),
                    "external_conversation_id": conv.external_conversation_id,
                    "conversation_status": conv.conversation_status,
                    "proposed_reply": msg.message_content,
                    "incoming_message": prev_incoming.message_content if prev_incoming else None,
                    "incoming_sender": (
                        prev_incoming.sender_external_id if prev_incoming else None
                    ),
                    "status": status_val,
                    "review_comment": latest_approval.review_comment if latest_approval else None,
                    "reviewed_at": (
                        latest_approval.reviewed_at.isoformat()
                        if latest_approval and latest_approval.reviewed_at
                        else None
                    ),
                    "sent_at": msg.sent_at.isoformat(),
                }
            )
        return {"counts": counts, "items": items}
