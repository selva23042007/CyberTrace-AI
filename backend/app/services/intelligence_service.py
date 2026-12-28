"""Intelligence extraction and intra-case relationship services."""

from __future__ import annotations

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.models.enums import (
    IndicatorClassification,
    IndicatorType,
    MatchType,
    VerificationStatus,
)
from app.models.intelligence import Indicator, IndicatorSource, Relationship
from app.repositories.conversation_repository import ConversationRepository, MessageRepository
from app.repositories.intelligence_repository import IndicatorRepository, RelationshipRepository
from app.services.audit_service import AuditService


class IntelligenceService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._indicators = IndicatorRepository(db)
        self._relationships = RelationshipRepository(db)
        self._messages = MessageRepository(db)
        self._conversations = ConversationRepository(db)
        self._audit = AuditService(db)

    def record_indicator_with_source(
        self,
        *,
        case_id: uuid.UUID,
        message_id: uuid.UUID,
        indicator_type: IndicatorType,
        display_value: str,
        normalized_value: str,
        classification: IndicatorClassification,
        confidence_score: float,
        source_excerpt: str,
        extraction_method: str,
        extracted_by_agent: str | None = None,
    ) -> Indicator:
        if not (0.0 <= confidence_score <= 1.0):
            raise AppError("confidence_score must be between 0.0 and 1.0.", code="INVALID_SCORE")

        message = self._messages.get_by_id(message_id)
        if message is None:
            raise NotFoundError("Source message not found.")
        conversation = self._conversations.get_by_id(message.conversation_id)
        if conversation is None or conversation.case_id != case_id:
            raise AppError(
                "Source message does not belong to the specified case.",
                code="CROSS_CASE_REFERENCE_DENIED",
            )

        indicator = Indicator(
            case_id=case_id,
            indicator_type=indicator_type.value,
            normalized_value=normalized_value.strip().lower(),
            display_value=display_value.strip(),
            classification=classification.value,
            confidence_score=confidence_score,
            verification_status=VerificationStatus.UNVERIFIED.value,
            extracted_by_agent=extracted_by_agent,
        )
        try:
            self._indicators.add(indicator)
            self._indicators.add_source(
                IndicatorSource(
                    indicator_id=indicator.id,
                    message_id=message_id,
                    source_excerpt=source_excerpt,
                    extraction_method=extraction_method,
                )
            )
            self._db.commit()
        except IntegrityError as exc:
            self._db.rollback()
            raise ConflictError("Failed to persist indicator or source link.") from exc
        self._db.refresh(indicator)
        return indicator

    def create_relationship(
        self,
        *,
        case_id: uuid.UUID,
        source_indicator_id: uuid.UUID,
        target_indicator_id: uuid.UUID,
        relationship_type: str,
        match_type: MatchType,
        confidence_score: float,
        explanation: str,
        created_by_agent: str | None = None,
        actor_id: uuid.UUID | None = None,
    ) -> Relationship:
        if source_indicator_id == target_indicator_id:
            raise AppError("Self-loop relationships are not permitted.", code="INVALID_RELATION")

        src = self._indicators.get_by_id(source_indicator_id)
        tgt = self._indicators.get_by_id(target_indicator_id)
        if src is None or tgt is None:
            raise NotFoundError("Source or target indicator not found.")
        if src.case_id != case_id or tgt.case_id != case_id:
            raise AppError(
                "Cross-case indicator relationships are prohibited.",
                code="CROSS_CASE_REFERENCE_DENIED",
            )

        relation = Relationship(
            case_id=case_id,
            source_indicator_id=source_indicator_id,
            target_indicator_id=target_indicator_id,
            relationship_type=relationship_type.strip(),
            match_type=match_type.value,
            confidence_score=confidence_score,
            explanation=explanation.strip(),
            created_by_agent=created_by_agent,
        )
        try:
            self._relationships.add(relation)
            self._audit.record(
                action="relationships.create",
                actor_user_id=actor_id,
                case_id=case_id,
                resource_type="relationship",
                resource_id=str(relation.id),
                metadata={"match_type": match_type.value},
            )
            self._db.commit()
        except IntegrityError as exc:
            self._db.rollback()
            raise ConflictError("Relationship violates integrity constraints.") from exc
        self._db.refresh(relation)
        return relation
