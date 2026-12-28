"""Configurable, explainable Fraud Pattern Analysis Engine with human review."""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.models.control import Approval
from app.models.conversation import Conversation, Message
from app.models.enums import ApprovalStatus, MatchType
from app.models.evidence import Evidence
from app.models.intelligence import Indicator, Relationship
from app.schemas.intelligence_graph import FraudPatternCandidate
from app.services.audit_service import AuditService


@dataclass(frozen=True)
class FraudPatternDefinition:
    category: str
    title: str
    keywords: tuple[str, ...]
    unresolved_question: str


# Declarative, extensible pattern catalog (no agent changes needed to add new patterns).
DEFAULT_PATTERN_DEFINITIONS: tuple[FraudPatternDefinition, ...] = (
    FraudPatternDefinition(
        category="investment_trading_fraud",
        title="Investment & Trading Fraud Indicators",
        keywords=("guaranteed return", "crypto profit", "double money", "trading group"),
        unresolved_question=(
            "Can the referenced investment entity or payment channel be verified independently?"
        ),
    ),
    FraudPatternDefinition(
        category="employment_recruitment_fraud",
        title="Employment & Recruitment Fraud Indicators",
        keywords=("registration fee", "job offer", "hiring deposit", "interview fee"),
        unresolved_question=(
            "Is the claimed employer registered and authorizing this recruitment contact?"
        ),
    ),
    FraudPatternDefinition(
        category="task_based_fraud",
        title="Task-Based Fraud Indicators",
        keywords=("like and subscribe", "daily task", "prepaid task", "review reward"),
        unresolved_question=(
            "Are upfront deposits requested before unlocking purported task payouts?"
        ),
    ),
    FraudPatternDefinition(
        category="ecommerce_fraud",
        title="Fraudulent E-Commerce Indicators",
        keywords=("advance payment", "courier fee", "customs charge", "order hold"),
        unresolved_question=(
            "Does the referenced marketplace domain match an authorized merchant?"
        ),
    ),
    FraudPatternDefinition(
        category="customer_care_impersonation",
        title="Customer-Care Impersonation Indicators",
        keywords=("bank official", "kyc expired", "account blocked", "customer care"),
        unresolved_question=(
            "Does the contact origin match official published support channels?"
        ),
    ),
    FraudPatternDefinition(
        category="loan_financial_fraud",
        title="Loan & Financial-Service Fraud Indicators",
        keywords=("instant loan", "processing fee", "credit release", "sanction charge"),
        unresolved_question=(
            "Is the purported lender licensed with an authorized financial regulator?"
        ),
    ),
    FraudPatternDefinition(
        category="payment_deception",
        title="Payment-Related Deception Indicators",
        keywords=("refund link", "scan qr", "collect request", "upi pin", "wrong transfer"),
        unresolved_question=(
            "Are payment identifiers corroborated across independent case evidence?"
        ),
    ),
)


def _deterministic_pattern_id(case_id: uuid.UUID, category: str) -> str:
    digest = hashlib.sha256(f"{case_id}:{category}".encode()).hexdigest()[:16]
    return f"pat_{digest}"


class FraudPatternAnalysisService:
    """Evaluates persisted case records against explainable fraud-pattern rules."""

    def __init__(
        self,
        db: Session,
        definitions: tuple[FraudPatternDefinition, ...] = DEFAULT_PATTERN_DEFINITIONS,
    ) -> None:
        self._db = db
        self._definitions = definitions
        self._audit = AuditService(db)

    def analyze_case_patterns(self, case_id: uuid.UUID) -> list[FraudPatternCandidate]:
        messages = list(
            self._db.scalars(
                select(Message)
                .join(Conversation, Message.conversation_id == Conversation.id)
                .where(Conversation.case_id == case_id)
                .order_by(Message.sent_at.asc())
            ).all()
        )
        indicators = list(
            self._db.scalars(select(Indicator).where(Indicator.case_id == case_id)).all()
        )
        evidences = list(
            self._db.scalars(select(Evidence).where(Evidence.case_id == case_id)).all()
        )
        contradictions = [
            rel.explanation
            for rel in self._db.scalars(
                select(Relationship).where(
                    Relationship.case_id == case_id,
                    Relationship.match_type == MatchType.CONTRADICTORY.value,
                )
            ).all()
        ]
        review_approvals = list(
            self._db.scalars(
                select(Approval)
                .where(
                    Approval.case_id == case_id,
                    Approval.approval_type.like("fraud_pattern_review:%"),
                )
                .order_by(Approval.requested_at.desc())
            ).all()
        )
        reviews_by_pattern: dict[str, list[Approval]] = {}
        for ap in review_approvals:
            pat_id = ap.approval_type.split(":", 1)[1]
            reviews_by_pattern.setdefault(pat_id, []).append(ap)

        directly_observed = [
            f"{i.indicator_type}:{i.display_value}"
            for i in indicators
            if i.classification == "directly_observed"
        ]
        unverified_claims = [
            f"{i.indicator_type}:{i.display_value}"
            for i in indicators
            if i.classification == "unverified_claim"
        ]
        evidence_ids = [str(e.id) for e in evidences]

        results: list[FraudPatternCandidate] = []
        for pattern in self._definitions:
            matched_signals: set[str] = set()
            relevant_msg_ids: list[str] = []
            for msg in messages:
                low = msg.message_content.lower()
                hits = [kw for kw in pattern.keywords if kw in low]
                if hits:
                    matched_signals.update(hits)
                    relevant_msg_ids.append(str(msg.id))

            if not matched_signals:
                continue

            pat_id = _deterministic_pattern_id(case_id, pattern.category)
            pat_reviews = reviews_by_pattern.get(pat_id, [])
            current_status = (
                pat_reviews[0].approval_status
                if pat_reviews
                else ApprovalStatus.PENDING_REVIEW.value
            )
            base_conf = min(0.85, 0.35 + 0.15 * len(matched_signals) + 0.05 * len(evidence_ids))
            if contradictions:
                base_conf = max(0.15, base_conf - 0.10)

            results.append(
                FraudPatternCandidate(
                    pattern_id=pat_id,
                    case_id=case_id,
                    category=pattern.category,
                    title=pattern.title,
                    observed_indicators=[
                        f"{i.indicator_type}:{i.display_value}" for i in indicators
                    ],
                    relevant_message_ids=relevant_msg_ids,
                    supporting_evidence_ids=evidence_ids,
                    contradicting_evidence=contradictions,
                    matched_signals=sorted(matched_signals),
                    directly_observed=directly_observed,
                    unverified_claims=unverified_claims,
                    ai_interpretation=(
                        f"Possible association with {pattern.title.lower()} based on "
                        f"{len(matched_signals)} observed signal(s) across "
                        f"{len(relevant_msg_ids)} message(s). Requires authorized verification; "
                        "does not establish criminal intent or identity."
                    ),
                    confidence_assessment=round(base_conf, 2),
                    unresolved_questions=[pattern.unresolved_question],
                    review_status=current_status,
                    review_required=True,
                    review_history=[
                        {
                            "id": str(r.id),
                            "approval_status": r.approval_status,
                            "reviewed_by": str(r.reviewed_by) if r.reviewed_by else None,
                            "review_comment": r.review_comment,
                            "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
                        }
                        for r in pat_reviews
                    ],
                )
            )
        return results

    def review_pattern(
        self,
        *,
        case_id: uuid.UUID,
        pattern_id: str,
        decision: str,
        reviewer_id: uuid.UUID,
        comment: str,
        ip_address: str | None = None,
    ) -> dict[str, object]:
        mapping = {
            "approved": ApprovalStatus.APPROVED.value,
            "rejected": ApprovalStatus.REJECTED.value,
            "requires_revision": ApprovalStatus.PENDING_REVIEW.value,
            "pending": ApprovalStatus.PENDING_REVIEW.value,
        }
        status_value = mapping.get(decision.strip().lower())
        if status_value is None:
            raise ConflictError(f"Unsupported pattern review decision '{decision}'.")

        approval = Approval(
            case_id=case_id,
            requested_by=reviewer_id,
            reviewed_by=reviewer_id,
            approval_type=f"fraud_pattern_review:{pattern_id}",
            approval_status=status_value,
            review_comment=comment.strip() or None,
            reviewed_at=datetime.now(UTC),
        )
        self._db.add(approval)
        self._audit.record(
            action="intelligence.pattern.review",
            actor_user_id=reviewer_id,
            case_id=case_id,
            resource_type="fraud_pattern",
            resource_id=pattern_id,
            ip_address=ip_address,
            metadata={"decision": decision, "approval_status": status_value},
        )
        self._db.commit()
        self._db.refresh(approval)
        return {
            "pattern_id": pattern_id,
            "case_id": str(case_id),
            "decision": decision,
            "approval_status": approval.approval_status,
            "review_comment": approval.review_comment,
            "reviewed_at": approval.reviewed_at.isoformat() if approval.reviewed_at else None,
        }
