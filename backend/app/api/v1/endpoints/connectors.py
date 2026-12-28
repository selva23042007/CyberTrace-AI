"""REST API endpoints for Platform Connectors (Telegram + Synthetic) & Outbound Approval."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import (
    authorize_nested_case_resource,
    get_client_ip,
    get_current_user,
    require_permissions,
)
from app.connectors.registry import get_connector_registry
from app.connectors.schemas import OutboundApprovalState
from app.connectors.telegram import TelegramBotConnector
from app.core.exceptions import AuthorizationError, NotFoundError
from app.core.responses import ok, paginated
from app.database.session import get_db
from app.models.conversation import Conversation, Message
from app.models.user import User
from app.schemas.common import ApiResponse
from app.security.rbac import Permission, has_all_permissions
from app.services.connector_service import ConnectorService

logger = logging.getLogger("cybertrace.connectors.api")
router = APIRouter(prefix="/connectors", tags=["Connectors"])


class ApprovalCommentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    comment: str = Field(default="", max_length=1000)


class OutboundSendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connector_id: str = Field(..., min_length=1, max_length=64)
    recipient: str = Field(..., min_length=1, max_length=160)


class TestMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message_id: uuid.UUID
    recipient: str = Field(..., min_length=1, max_length=160)


@router.get("", response_model=ApiResponse[list[dict[str, Any]]])
def list_connectors(
    current_user: User = Depends(require_permissions(Permission.SYSTEM_READ)),
) -> ApiResponse[list[dict[str, Any]]]:
    items = [
        c.get_status().model_dump(mode="json")
        for c in get_connector_registry().list_connectors()
    ]
    return ok(items)


@router.get("/status", response_model=ApiResponse[list[dict[str, Any]]])
def get_all_connector_statuses(
    current_user: User = Depends(require_permissions(Permission.SYSTEM_READ)),
) -> ApiResponse[list[dict[str, Any]]]:
    items = [
        c.get_status().model_dump(mode="json")
        for c in get_connector_registry().list_connectors()
    ]
    return ok(items)


# --- Telegram Bot API endpoints (sole external messaging connector) ---


@router.get("/telegram/status", response_model=ApiResponse[dict[str, Any]])
def telegram_status(
    current_user: User = Depends(require_permissions(Permission.SYSTEM_READ)),
) -> ApiResponse[dict[str, Any]]:
    connector = get_connector_registry().get("telegram")
    if connector is None:
        raise NotFoundError("Telegram connector not registered.")
    return ok(connector.get_status().model_dump(mode="json"))


@router.post("/telegram/validate", response_model=ApiResponse[dict[str, Any]])
def telegram_validate(
    current_user: User = Depends(require_permissions(Permission.SYSTEM_CONNECTORS_MANAGE)),
) -> ApiResponse[dict[str, Any]]:
    connector = get_connector_registry().get("telegram")
    if connector is None:
        raise NotFoundError("Telegram connector not registered.")
    valid, detail = connector.validate_configuration()
    return ok({"connector_id": "telegram", "valid": valid, "detail": detail})


@router.post("/telegram/webhook", response_model=ApiResponse[dict[str, Any]])
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    connector = get_connector_registry().get("telegram")
    if not isinstance(connector, TelegramBotConnector):
        raise NotFoundError("Telegram connector not registered.")
    if not connector.verify_webhook_secret(x_telegram_bot_api_secret_token):
        logger.warning(
            "Telegram webhook rejected due to invalid secret token",
            extra={"extra_fields": {"event": "telegram.webhook.invalid_secret"}},
        )
        raise AuthorizationError("Invalid Telegram webhook secret token.")
    payload = await request.json()
    normalized = connector.normalize_message(payload)
    for norm_msg in normalized:
        if not connector.is_chat_allowed(norm_msg.external_conversation_id):
            logger.warning(
                "Telegram webhook rejected unauthorized chat",
                extra={"extra_fields": {"event": "telegram.webhook.unauthorized_chat"}},
            )
            raise AuthorizationError("Unauthorized Telegram chat ID.")
    ext_event_id = str(payload.get("update_id") or uuid.uuid4().hex)
    event, is_dup = ConnectorService(db).record_inbound_event(
        connector_id="telegram",
        external_event_id=ext_event_id,
        event_type="telegram_update",
        payload=payload,
        normalized_messages=normalized,
    )
    return ok(
        {
            "event_id": str(event.id),
            "duplicate": is_dup,
            "normalized_count": len(normalized),
        }
    )


@router.post("/telegram/test-message", response_model=ApiResponse[dict[str, Any]])
async def telegram_test_message(
    payload: TestMessageRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    msg = db.get(Message, payload.message_id)
    if msg is None:
        raise NotFoundError("Message not found.")
    conv = db.get(Conversation, msg.conversation_id)
    if conv is None:
        raise NotFoundError("Conversation not found.")
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=conv.case_id,
        required_permission=Permission.CONVERSATIONS_MANAGE,
        resource_type="message",
        resource_id=msg.id,
    )
    res = await ConnectorService(db).send_approved_message(
        message_id=msg.id,
        connector_id="telegram",
        recipient=payload.recipient,
        actor_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    return ok(res)


# --- Outbound Message Approval Gate ---


@router.get("/outbound-queue", response_model=ApiResponse[dict[str, Any]])
def get_outbound_queue(
    current_user: User = Depends(require_permissions(Permission.CONVERSATIONS_READ)),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    role_names = [r.name for r in current_user.roles]
    can_view_all = has_all_permissions(role_names, [Permission.CASES_VIEW_ALL])
    data = ConnectorService(db).list_outbound_queue(
        user_id=current_user.id,
        can_view_all=can_view_all,
    )
    return ok(data)


@router.post(
    "/messages/{message_id}/approve",
    response_model=ApiResponse[dict[str, Any]],
    status_code=status.HTTP_200_OK,
)
def approve_outbound_message(
    message_id: uuid.UUID,
    payload: ApprovalCommentRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    msg = db.get(Message, message_id)
    if msg is None:
        raise NotFoundError("Message not found.")
    conv = db.get(Conversation, msg.conversation_id)
    if conv is None:
        raise NotFoundError("Conversation not found.")
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=conv.case_id,
        required_permission=Permission.RELATIONSHIPS_REVIEW,
        resource_type="message",
        resource_id=msg.id,
    )
    approval = ConnectorService(db).set_outbound_approval(
        message_id=msg.id,
        decision=OutboundApprovalState.APPROVED,
        reviewer_id=current_user.id,
        comment=payload.comment,
        ip_address=get_client_ip(request),
    )
    return ok({"approval_id": str(approval.id), "status": approval.approval_status})


@router.post(
    "/messages/{message_id}/reject",
    response_model=ApiResponse[dict[str, Any]],
    status_code=status.HTTP_200_OK,
)
def reject_outbound_message(
    message_id: uuid.UUID,
    payload: ApprovalCommentRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    msg = db.get(Message, message_id)
    if msg is None:
        raise NotFoundError("Message not found.")
    conv = db.get(Conversation, msg.conversation_id)
    if conv is None:
        raise NotFoundError("Conversation not found.")
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=conv.case_id,
        required_permission=Permission.RELATIONSHIPS_REVIEW,
        resource_type="message",
        resource_id=msg.id,
    )
    approval = ConnectorService(db).set_outbound_approval(
        message_id=msg.id,
        decision=OutboundApprovalState.REJECTED,
        reviewer_id=current_user.id,
        comment=payload.comment,
        ip_address=get_client_ip(request),
    )
    return ok({"approval_id": str(approval.id), "status": approval.approval_status})


@router.post("/messages/{message_id}/send", response_model=ApiResponse[dict[str, Any]])
async def send_approved_outbound_message(
    message_id: uuid.UUID,
    payload: OutboundSendRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    msg = db.get(Message, message_id)
    if msg is None:
        raise NotFoundError("Message not found.")
    conv = db.get(Conversation, msg.conversation_id)
    if conv is None:
        raise NotFoundError("Conversation not found.")
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=conv.case_id,
        required_permission=Permission.CONVERSATIONS_MANAGE,
        resource_type="message",
        resource_id=msg.id,
    )
    res = await ConnectorService(db).send_approved_message(
        message_id=msg.id,
        connector_id=payload.connector_id,
        recipient=payload.recipient,
        actor_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    return ok(res)


# --- Generic Connector Lifecycle Endpoints ---


@router.get("/{connector_id}", response_model=ApiResponse[dict[str, Any]])
def get_connector_detail(
    connector_id: str,
    current_user: User = Depends(require_permissions(Permission.SYSTEM_READ)),
) -> ApiResponse[dict[str, Any]]:
    connector = get_connector_registry().get(connector_id)
    if connector is None:
        raise NotFoundError(f"Connector '{connector_id}' not found.")
    return ok(connector.get_status().model_dump(mode="json"))


@router.post("/{connector_id}/validate", response_model=ApiResponse[dict[str, Any]])
def validate_connector(
    connector_id: str,
    current_user: User = Depends(require_permissions(Permission.SYSTEM_CONNECTORS_MANAGE)),
) -> ApiResponse[dict[str, Any]]:
    connector = get_connector_registry().get(connector_id)
    if connector is None:
        raise NotFoundError(f"Connector '{connector_id}' not found.")
    valid, detail = connector.validate_configuration()
    return ok({"connector_id": connector_id, "valid": valid, "detail": detail})


@router.post("/{connector_id}/connect", response_model=ApiResponse[dict[str, Any]])
async def connect_connector(
    connector_id: str,
    current_user: User = Depends(require_permissions(Permission.SYSTEM_CONNECTORS_MANAGE)),
) -> ApiResponse[dict[str, Any]]:
    connector = get_connector_registry().get(connector_id)
    if connector is None:
        raise NotFoundError(f"Connector '{connector_id}' not found.")
    status_info = await connector.connect()
    return ok(status_info.model_dump(mode="json"))


@router.post("/{connector_id}/disconnect", response_model=ApiResponse[dict[str, Any]])
async def disconnect_connector(
    connector_id: str,
    current_user: User = Depends(require_permissions(Permission.SYSTEM_CONNECTORS_MANAGE)),
) -> ApiResponse[dict[str, Any]]:
    connector = get_connector_registry().get(connector_id)
    if connector is None:
        raise NotFoundError(f"Connector '{connector_id}' not found.")
    status_info = await connector.disconnect()
    return ok(status_info.model_dump(mode="json"))


@router.get("/{connector_id}/health", response_model=ApiResponse[dict[str, Any]])
async def connector_health(
    connector_id: str,
    current_user: User = Depends(require_permissions(Permission.SYSTEM_READ)),
) -> ApiResponse[dict[str, Any]]:
    connector = get_connector_registry().get(connector_id)
    if connector is None:
        raise NotFoundError(f"Connector '{connector_id}' not found.")
    h = await connector.health_check()
    return ok(
        {
            "connector_id": h.connector_id,
            "configured": h.configured,
            "sandbox_mode": h.sandbox_mode,
            "state": h.state.value,
            "detail": h.detail,
        }
    )


@router.get("/{connector_id}/events", response_model=ApiResponse[dict[str, Any]])
def connector_events(
    connector_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(require_permissions(Permission.SYSTEM_CONNECTORS_MANAGE)),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    rows, total = ConnectorService(db).list_events(
        connector_id=connector_id, page=page, page_size=page_size
    )
    return paginated(
        [
            {
                "id": str(e.id),
                "event_type": e.event_type,
                "external_event_id": e.external_event_id,
                "processing_status": e.processing_status,
                "received_at": e.received_at.isoformat(),
                "processed_at": e.processed_at.isoformat() if e.processed_at else None,
            }
            for e in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )
