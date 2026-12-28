"""Conversation management, message provenance, and lifecycle control REST endpoints."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.api.deps import authorize_nested_case_resource, get_client_ip, get_current_user
from app.core.responses import ok, paginated
from app.database.session import get_db
from app.models.enums import ConversationStatus
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.conversation import (
    ConversationControlRequest,
    ConversationCreateRequest,
    ConversationResponse,
    ConversationUpdateRequest,
    MessageCreateRequest,
    MessageResponse,
)
from app.security.rbac import Permission
from app.services.conversation_service import ConversationService

router = APIRouter(tags=["Conversations"])


@router.post(
    "/cases/{case_id}/conversations",
    response_model=ApiResponse[ConversationResponse],
    status_code=status.HTTP_201_CREATED,
)
def create_conversation(
    case_id: uuid.UUID,
    payload: ConversationCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[ConversationResponse]:
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=case_id,
        required_permission=Permission.CONVERSATIONS_MANAGE,
        resource_type="conversation",
    )
    conv = ConversationService(db).create_conversation(
        case_id=case_id,
        connected_account_id=payload.connected_account_id,
        external_conversation_id=payload.external_conversation_id,
        actor_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    return ok(ConversationResponse.model_validate(conv), message="Conversation created.")


@router.get("/cases/{case_id}/conversations", response_model=ApiResponse[dict[str, Any]])
def list_case_conversations(
    case_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=case_id,
        required_permission=Permission.CONVERSATIONS_READ,
        resource_type="conversation",
    )
    rows, total = ConversationService(db).list_by_case(
        case_id=case_id, page=page, page_size=page_size
    )
    return paginated(
        [ConversationResponse.model_validate(c).model_dump(mode="json") for c in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/conversations/{conversation_id}", response_model=ApiResponse[ConversationResponse])
def get_conversation(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[ConversationResponse]:
    service = ConversationService(db)
    conv = service.get_conversation(conversation_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=conv.case_id,
        required_permission=Permission.CONVERSATIONS_READ,
        resource_type="conversation",
        resource_id=conv.id,
    )
    return ok(ConversationResponse.model_validate(conv))


@router.patch("/conversations/{conversation_id}", response_model=ApiResponse[ConversationResponse])
def update_conversation(
    conversation_id: uuid.UUID,
    payload: ConversationUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[ConversationResponse]:
    service = ConversationService(db)
    conv = service.get_conversation(conversation_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=conv.case_id,
        required_permission=Permission.CONVERSATIONS_MANAGE,
        resource_type="conversation",
        resource_id=conv.id,
    )
    if payload.conversation_status is not None:
        conv = service.transition_status(
            conversation_id=conv.id,
            target_status=payload.conversation_status,
            actor_id=current_user.id,
            reason=payload.reason,
            ip_address=get_client_ip(request),
        )
    return ok(ConversationResponse.model_validate(conv))


@router.post(
    "/conversations/{conversation_id}/pause",
    response_model=ApiResponse[ConversationResponse],
)
def pause_conversation(
    conversation_id: uuid.UUID,
    request: Request,
    payload: ConversationControlRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[ConversationResponse]:
    service = ConversationService(db)
    conv = service.get_conversation(conversation_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=conv.case_id,
        required_permission=Permission.CONVERSATIONS_PAUSE,
        resource_type="conversation",
        resource_id=conv.id,
    )
    updated = service.transition_status(
        conversation_id=conv.id,
        target_status=ConversationStatus.PAUSED,
        actor_id=current_user.id,
        reason=payload.reason if payload else "Paused by investigator",
        audit_action="conversations.pause",
        ip_address=get_client_ip(request),
    )
    return ok(ConversationResponse.model_validate(updated), message="Conversation paused.")


@router.post(
    "/conversations/{conversation_id}/resume",
    response_model=ApiResponse[ConversationResponse],
)
def resume_conversation(
    conversation_id: uuid.UUID,
    request: Request,
    payload: ConversationControlRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[ConversationResponse]:
    service = ConversationService(db)
    conv = service.get_conversation(conversation_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=conv.case_id,
        required_permission=Permission.CONVERSATIONS_RESUME,
        resource_type="conversation",
        resource_id=conv.id,
    )
    updated = service.transition_status(
        conversation_id=conv.id,
        target_status=ConversationStatus.OPEN,
        actor_id=current_user.id,
        reason=payload.reason if payload else "Resumed by authorized operator",
        audit_action="conversations.resume",
        ip_address=get_client_ip(request),
    )
    return ok(ConversationResponse.model_validate(updated), message="Conversation resumed.")


@router.post(
    "/conversations/{conversation_id}/stop",
    response_model=ApiResponse[ConversationResponse],
)
def stop_conversation(
    conversation_id: uuid.UUID,
    request: Request,
    payload: ConversationControlRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[ConversationResponse]:
    service = ConversationService(db)
    conv = service.get_conversation(conversation_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=conv.case_id,
        required_permission=Permission.CONVERSATIONS_STOP,
        resource_type="conversation",
        resource_id=conv.id,
    )
    updated = service.transition_status(
        conversation_id=conv.id,
        target_status=ConversationStatus.CLOSED,
        actor_id=current_user.id,
        reason=payload.reason if payload else "Stopped by investigator",
        audit_action="conversations.stop",
        ip_address=get_client_ip(request),
    )
    return ok(ConversationResponse.model_validate(updated), message="Conversation stopped.")


@router.post(
    "/conversations/{conversation_id}/archive",
    response_model=ApiResponse[ConversationResponse],
)
def archive_conversation(
    conversation_id: uuid.UUID,
    request: Request,
    payload: ConversationControlRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[ConversationResponse]:
    service = ConversationService(db)
    conv = service.get_conversation(conversation_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=conv.case_id,
        required_permission=Permission.CONVERSATIONS_MANAGE,
        resource_type="conversation",
        resource_id=conv.id,
    )
    updated = service.transition_status(
        conversation_id=conv.id,
        target_status=ConversationStatus.ARCHIVED,
        actor_id=current_user.id,
        reason=payload.reason if payload else "Archived",
        audit_action="conversations.archive",
        ip_address=get_client_ip(request),
    )
    return ok(ConversationResponse.model_validate(updated), message="Conversation archived.")


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=ApiResponse[dict[str, Any]],
)
def list_messages(
    conversation_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, Any]]:
    service = ConversationService(db)
    conv = service.get_conversation(conversation_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=conv.case_id,
        required_permission=Permission.CONVERSATIONS_READ,
        resource_type="message",
        resource_id=conv.id,
    )
    rows, total = service.list_messages(
        conversation_id=conv.id, page=page, page_size=page_size
    )
    return paginated(
        [MessageResponse.model_validate(m).model_dump(mode="json") for m in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=ApiResponse[MessageResponse],
    status_code=status.HTTP_201_CREATED,
)
def create_message(
    conversation_id: uuid.UUID,
    payload: MessageCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[MessageResponse]:
    service = ConversationService(db)
    conv = service.get_conversation(conversation_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=conv.case_id,
        required_permission=Permission.CONVERSATIONS_MANAGE,
        resource_type="message",
        resource_id=conv.id,
    )
    msg = service.append_message(
        conversation_id=conv.id,
        external_message_id=payload.external_message_id,
        sender_type=payload.sender_type,
        sender_external_id=payload.sender_external_id,
        message_content=payload.message_content,
        message_type=payload.message_type,
        sent_at=payload.sent_at,
        source_metadata=payload.source_metadata,
        actor_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    return ok(MessageResponse.model_validate(msg), message="Message preserved.")


@router.get("/messages/{message_id}", response_model=ApiResponse[MessageResponse])
def get_message(
    message_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[MessageResponse]:
    service = ConversationService(db)
    msg = service.get_message(message_id)
    conv = service.get_conversation(msg.conversation_id)
    authorize_nested_case_resource(
        db,
        user=current_user,
        case_id=conv.case_id,
        required_permission=Permission.CONVERSATIONS_READ,
        resource_type="message",
        resource_id=msg.id,
    )
    return ok(MessageResponse.model_validate(msg))
