"""AI orchestration, idempotent PostgreSQL persistence, and investigator review service."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.base import LLMProvider, build_llm_provider
from app.agents.orchestration.state import WorkflowStatus
from app.agents.orchestration.workflow import build_investigation_graph
from app.core.exceptions import ConflictError, NotFoundError, ServiceUnavailableError
from app.models.ai_agent import AgentRun, AIDecision
from app.models.case import Case
from app.models.control import Approval
from app.models.conversation import Conversation, Message
from app.models.enums import (
    ApprovalStatus,
    ExecutionStatus,
    ReviewStatus,
    VerificationStatus,
)
from app.models.evidence import Evidence
from app.models.intelligence import (
    CorrelationRun,
    Indicator,
    IndicatorSource,
    Profile,
    ProfileIndicator,
    Relationship,
)
from app.services.audit_service import AuditService

_provider_override: LLMProvider | None = None


def set_llm_provider_override(provider: LLMProvider | None) -> None:
    """Test-only hook allowing integration tests to inject DeterministicMockLLMProvider."""
    global _provider_override
    _provider_override = provider


def get_active_llm_provider() -> LLMProvider:
    if _provider_override is not None:
        return _provider_override
    return build_llm_provider()


class AIOrchestrationService:
    def __init__(self, db: Session, provider: LLMProvider | None = None) -> None:
        self._db = db
        self._provider = provider or get_active_llm_provider()
        self._audit = AuditService(db)

    def _load_messages_for_case(
        self,
        *,
        case_id: uuid.UUID,
        conversation_id: uuid.UUID | None = None,
    ) -> list[Message]:
        stmt = (
            select(Message)
            .join(Conversation, Message.conversation_id == Conversation.id)
            .where(Conversation.case_id == case_id)
        )
        if conversation_id is not None:
            stmt = stmt.where(Message.conversation_id == conversation_id)
        stmt = stmt.order_by(Message.sent_at.asc(), Message.received_at.asc())
        return list(self._db.scalars(stmt).all())

    def _load_evidence_refs(self, case_id: uuid.UUID) -> list[str]:
        stmt = select(Evidence.id).where(Evidence.case_id == case_id)
        return [str(eid) for eid in self._db.scalars(stmt).all()]

    async def run_analysis(
        self,
        *,
        case_id: uuid.UUID,
        actor_id: uuid.UUID,
        conversation_id: uuid.UUID | None = None,
        ip_address: str | None = None,
    ) -> AgentRun:
        if self._db.get(Case, case_id) is None:
            raise NotFoundError("Case not found.")
        if conversation_id is not None:
            conv = self._db.get(Conversation, conversation_id)
            if conv is None or conv.case_id != case_id:
                raise NotFoundError("Conversation not found.")

        run = AgentRun(
            case_id=case_id,
            conversation_id=conversation_id,
            agent_name="cybertrace_multi_agent_workflow",
            agent_version="1.0.0",
            execution_status=ExecutionStatus.RUNNING.value,
            input_reference=(
                f"conversation:{conversation_id}" if conversation_id else f"case:{case_id}"
            ),
        )
        self._db.add(run)
        self._db.flush()

        # Fail closed when no real provider is configured (and no explicit mock override).
        if not self._provider.is_configured:
            run.execution_status = ExecutionStatus.FAILED.value
            run.error_message = "LLM provider is not configured."
            run.completed_at = datetime.now(UTC)
            self._audit.record(
                action="ai.analyze",
                outcome="failure",
                actor_user_id=actor_id,
                case_id=case_id,
                resource_type="agent_run",
                resource_id=str(run.id),
                ip_address=ip_address,
                metadata={"reason": "provider_unconfigured"},
            )
            self._db.commit()
            raise ServiceUnavailableError(
                "LLM provider is not configured. Configure LLM_PROVIDER, LLM_MODEL, and API key."
            )

        db_messages = self._load_messages_for_case(
            case_id=case_id, conversation_id=conversation_id
        )
        msg_refs = [
            {
                "message_id": str(m.id),
                "conversation_id": str(m.conversation_id),
                "sender_type": m.sender_type,
                "sent_at": m.sent_at.isoformat(),
                "content": m.message_content,
            }
            for m in db_messages
        ]
        evidence_refs = self._load_evidence_refs(case_id)

        graph = build_investigation_graph(self._provider)
        initial_state = {
            "case_id": str(case_id),
            "conversation_id": str(conversation_id) if conversation_id else None,
            "run_id": str(run.id),
            "synthetic_environment": True,
            "message_references": msg_refs,
            "evidence_references": evidence_refs,
            "agent_execution_metadata": [],
            "validation_errors": [],
            "review_requirements": [],
            "risk_flags": [],
        }

        try:
            final_state = await graph.ainvoke(initial_state)
        except Exception as exc:
            run.execution_status = ExecutionStatus.FAILED.value
            run.error_message = f"Workflow execution failed: {type(exc).__name__}"
            run.completed_at = datetime.now(UTC)
            self._audit.record(
                action="ai.analyze",
                outcome="failure",
                actor_user_id=actor_id,
                case_id=case_id,
                resource_type="agent_run",
                resource_id=str(run.id),
                ip_address=ip_address,
                metadata={"error_type": type(exc).__name__},
            )
            self._db.commit()
            raise

        if final_state.get("workflow_status") == WorkflowStatus.FAILED.value:
            run.execution_status = ExecutionStatus.FAILED.value
            run.error_message = "; ".join(final_state.get("validation_errors", []))
            run.completed_at = datetime.now(UTC)
            self._db.commit()
            raise ServiceUnavailableError(run.error_message or "Workflow validation failed.")

        # Idempotently persist indicators, sources, relationships, profile lead, and approval.
        indicator_map = self._persist_indicators_idempotent(
            case_id=case_id,
            raw_indicators=final_state.get("extracted_indicators", []),
        )
        rel_ids = self._persist_relationships_idempotent(
            case_id=case_id,
            raw_candidates=final_state.get("correlation_candidates", []),
            indicator_map=indicator_map,
        )
        corr_run = CorrelationRun(
            case_id=case_id,
            agent_version="1.0.0",
            execution_status=ExecutionStatus.SUCCEEDED.value,
            completed_at=datetime.now(UTC),
            result_summary={
                "candidate_count": len(final_state.get("correlation_candidates", [])),
                "persisted_count": len(rel_ids),
            },
        )
        self._db.add(corr_run)

        profile_data = final_state.get("profiling_results")
        if profile_data:
            profile = Profile(
                case_id=case_id,
                profile_type=str(profile_data.get("profile_type", "investigation_lead")),
                display_name=str(profile_data["display_name"]),
                summary=str(profile_data["summary"]),
                confidence_score=float(profile_data["confidence_assessment"]),
                verification_status=VerificationStatus.UNVERIFIED.value,
            )
            self._db.add(profile)
            self._db.flush()
            for ind_id in set(indicator_map.values()):
                self._db.add(
                    ProfileIndicator(
                        profile_id=profile.id,
                        indicator_id=ind_id,
                        association_status=ReviewStatus.PENDING_REVIEW.value,
                    )
                )

        # Record explainable AI decision & pending human-in-the-loop approval.
        conv_ctx = final_state.get("conversation_context", {})
        self._db.add(
            AIDecision(
                agent_run_id=run.id,
                decision_type="workflow_analysis_completed",
                decision_summary=str(
                    conv_ctx.get("conversation_summary", "Multi-agent analysis completed.")
                ),
                confidence_score=float(
                    (profile_data or {}).get("confidence_assessment", 0.5)
                ),
                requires_review=True,
                review_status=ReviewStatus.PENDING_REVIEW.value,
            )
        )
        self._db.add(
            Approval(
                case_id=case_id,
                conversation_id=conversation_id,
                requested_by=actor_id,
                approval_type="ai_analysis_review",
                approval_status=ApprovalStatus.PENDING_REVIEW.value,
            )
        )

        run.execution_status = ExecutionStatus.SUCCEEDED.value
        run.completed_at = datetime.now(UTC)
        run.output_data = {
            "provider": self._provider.provider_name,
            "is_mock": self._provider.is_mock,
            "workflow_status": final_state.get("workflow_status"),
            "conversation_context": conv_ctx,
            "indicators_count": len(final_state.get("extracted_indicators", [])),
            "relationships_count": len(final_state.get("correlation_candidates", [])),
            "profile_lead": profile_data,
            "risk_flags": final_state.get("risk_flags", []),
            "review_requirements": final_state.get("review_requirements", []),
            "agent_execution_metadata": final_state.get("agent_execution_metadata", []),
            "validation_errors": final_state.get("validation_errors", []),
        }
        self._audit.record(
            action="ai.analyze",
            actor_user_id=actor_id,
            case_id=case_id,
            resource_type="agent_run",
            resource_id=str(run.id),
            ip_address=ip_address,
            metadata={
                "provider": self._provider.provider_name,
                "is_mock": self._provider.is_mock,
                "indicators_count": len(final_state.get("extracted_indicators", [])),
                "risk_flags_count": len(final_state.get("risk_flags", [])),
            },
        )
        self._db.commit()
        self._db.refresh(run)
        return run

    def _persist_indicators_idempotent(
        self,
        *,
        case_id: uuid.UUID,
        raw_indicators: list[dict[str, Any]],
    ) -> dict[str, uuid.UUID]:
        key_to_id: dict[str, uuid.UUID] = {}
        for item in raw_indicators:
            itype = str(item["indicator_type"])
            norm = str(item["normalized_value"]).strip().lower()
            msg_id = uuid.UUID(str(item["source_message_id"]))
            full_key = f"{itype}:{norm}:{msg_id}"

            existing = self._db.scalar(
                select(Indicator).where(
                    Indicator.case_id == case_id,
                    Indicator.indicator_type == itype,
                    Indicator.normalized_value == norm,
                )
            )
            if existing is None:
                existing = Indicator(
                    case_id=case_id,
                    indicator_type=itype,
                    normalized_value=norm,
                    display_value=str(item["display_value"]),
                    classification=str(item["classification"]),
                    confidence_score=float(item["confidence_score"]),
                    verification_status=VerificationStatus.UNVERIFIED.value,
                    extracted_by_agent=(
                        f"information_extraction_agent@{item.get('agent_version', '1.0.0')}"
                    ),
                )
                self._db.add(existing)
                self._db.flush()

            existing_src = self._db.scalar(
                select(IndicatorSource).where(
                    IndicatorSource.indicator_id == existing.id,
                    IndicatorSource.message_id == msg_id,
                )
            )
            if existing_src is None:
                self._db.add(
                    IndicatorSource(
                        indicator_id=existing.id,
                        message_id=msg_id,
                        source_excerpt=str(item["source_excerpt"]),
                        extraction_method=str(item["extraction_method"]),
                    )
                )
                self._db.flush()
            key_to_id[full_key] = existing.id
        return key_to_id

    def _persist_relationships_idempotent(
        self,
        *,
        case_id: uuid.UUID,
        raw_candidates: list[dict[str, Any]],
        indicator_map: dict[str, uuid.UUID],
    ) -> list[uuid.UUID]:
        persisted: list[uuid.UUID] = []
        for cand in raw_candidates:
            src_id = indicator_map.get(str(cand["source_indicator_key"]))
            tgt_id = indicator_map.get(str(cand["target_indicator_key"]))
            if not src_id or not tgt_id or src_id == tgt_id:
                continue
            rel_type = str(cand["relationship_type"])
            existing = self._db.scalar(
                select(Relationship).where(
                    Relationship.case_id == case_id,
                    Relationship.source_indicator_id == src_id,
                    Relationship.target_indicator_id == tgt_id,
                    Relationship.relationship_type == rel_type,
                )
            )
            if existing is not None:
                persisted.append(existing.id)
                continue
            rel = Relationship(
                case_id=case_id,
                source_indicator_id=src_id,
                target_indicator_id=tgt_id,
                relationship_type=rel_type,
                match_type=str(cand["match_type"]),
                confidence_score=float(cand["confidence_score"]),
                explanation=str(cand["explanation"]),
                review_status=ReviewStatus.PENDING_REVIEW.value,
                created_by_agent="intelligence_correlation_agent@1.0.0",
            )
            self._db.add(rel)
            self._db.flush()
            persisted.append(rel.id)
        return persisted

    def get_run(self, run_id: uuid.UUID) -> AgentRun:
        run = self._db.get(AgentRun, run_id)
        if run is None:
            raise NotFoundError("Agent run not found.")
        return run

    def list_runs_by_case(
        self, *, case_id: uuid.UUID, page: int = 1, page_size: int = 20
    ) -> tuple[list[AgentRun], int]:
        total = self._db.scalar(
            select(func.count(AgentRun.id)).where(AgentRun.case_id == case_id)
        ) or 0
        stmt = (
            select(AgentRun)
            .where(AgentRun.case_id == case_id)
            .order_by(AgentRun.started_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(self._db.scalars(stmt).all()), int(total)

    def list_indicators_by_case(
        self, *, case_id: uuid.UUID, page: int = 1, page_size: int = 50
    ) -> tuple[list[Indicator], int]:
        total = self._db.scalar(
            select(func.count(Indicator.id)).where(Indicator.case_id == case_id)
        ) or 0
        stmt = (
            select(Indicator)
            .where(Indicator.case_id == case_id)
            .order_by(Indicator.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(self._db.scalars(stmt).all()), int(total)

    def list_relationships_by_case(
        self, *, case_id: uuid.UUID, page: int = 1, page_size: int = 50
    ) -> tuple[list[Relationship], int]:
        total = self._db.scalar(
            select(func.count(Relationship.id)).where(Relationship.case_id == case_id)
        ) or 0
        stmt = (
            select(Relationship)
            .where(Relationship.case_id == case_id)
            .order_by(Relationship.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(self._db.scalars(stmt).all()), int(total)

    def list_profiles_by_case(
        self, *, case_id: uuid.UUID, page: int = 1, page_size: int = 20
    ) -> tuple[list[Profile], int]:
        total = self._db.scalar(
            select(func.count(Profile.id)).where(Profile.case_id == case_id)
        ) or 0
        stmt = (
            select(Profile)
            .where(Profile.case_id == case_id)
            .order_by(Profile.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(self._db.scalars(stmt).all()), int(total)

    def review_relationship(
        self,
        *,
        relationship: Relationship,
        decision: str,
        reviewer_id: uuid.UUID,
        comment: str,
        ip_address: str | None = None,
    ) -> Relationship:
        mapping = {
            "approved": ReviewStatus.APPROVED.value,
            "rejected": ReviewStatus.REJECTED.value,
            "requires_revision": ReviewStatus.NEEDS_REVISION.value,
            "needs_revision": ReviewStatus.NEEDS_REVISION.value,
            "pending": ReviewStatus.PENDING_REVIEW.value,
        }
        status_value = mapping.get(decision.strip().lower())
        if status_value is None:
            raise ConflictError(f"Unsupported review decision '{decision}'.")

        relationship.review_status = status_value
        relationship.reviewed_by = reviewer_id
        relationship.reviewed_at = datetime.now(UTC)

        approval_status = (
            ApprovalStatus.APPROVED.value
            if status_value == ReviewStatus.APPROVED.value
            else (
                ApprovalStatus.REJECTED.value
                if status_value == ReviewStatus.REJECTED.value
                else ApprovalStatus.PENDING_REVIEW.value
            )
        )
        self._db.add(
            Approval(
                case_id=relationship.case_id,
                relationship_id=relationship.id,
                requested_by=reviewer_id,
                reviewed_by=reviewer_id,
                approval_type="relationship_review",
                approval_status=approval_status,
                review_comment=comment.strip() or None,
                reviewed_at=datetime.now(UTC),
            )
        )
        self._audit.record(
            action="ai.relationship.review",
            actor_user_id=reviewer_id,
            case_id=relationship.case_id,
            resource_type="relationship",
            resource_id=str(relationship.id),
            ip_address=ip_address,
            metadata={"decision": status_value},
        )
        self._db.commit()
        self._db.refresh(relationship)
        return relationship

    def review_indicator(
        self,
        *,
        indicator: Indicator,
        decision: str,
        reviewer_id: uuid.UUID,
        comment: str,
        ip_address: str | None = None,
    ) -> Indicator:
        mapping = {
            "approved": VerificationStatus.VERIFIED.value,
            "verified": VerificationStatus.VERIFIED.value,
            "corroborated": VerificationStatus.CORROBORATED.value,
            "rejected": VerificationStatus.REJECTED.value,
            "requires_revision": VerificationStatus.DISPUTED.value,
            "disputed": VerificationStatus.DISPUTED.value,
        }
        status_value = mapping.get(decision.strip().lower())
        if status_value is None:
            raise ConflictError(f"Unsupported indicator review decision '{decision}'.")

        indicator.verification_status = status_value
        self._audit.record(
            action="ai.indicator.review",
            actor_user_id=reviewer_id,
            case_id=indicator.case_id,
            resource_type="indicator",
            resource_id=str(indicator.id),
            ip_address=ip_address,
            metadata={"decision": status_value, "comment_present": bool(comment.strip())},
        )
        self._db.commit()
        self._db.refresh(indicator)
        return indicator
