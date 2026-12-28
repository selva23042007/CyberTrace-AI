"""Authoritative PostgreSQL-backed Intelligence Graph & Cross-Conversation Correlation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.correlation_agent import IntelligenceCorrelationAgent
from app.core.exceptions import NotFoundError
from app.models.case import Case
from app.models.connector import ConnectedAccount
from app.models.control import Approval
from app.models.conversation import Conversation, Message
from app.models.enums import ExecutionStatus, MatchType, ReviewStatus
from app.models.evidence import Evidence
from app.models.intelligence import (
    CorrelationRun,
    Indicator,
    IndicatorSource,
    Profile,
    ProfileIndicator,
    Relationship,
)
from app.schemas.intelligence_graph import (
    CorrelationExecutionResponse,
    GraphEdge,
    GraphNode,
    GraphResponse,
    GraphSummary,
    IndicatorSourceDetail,
    RelationshipDetailResponse,
)
from app.services.audit_service import AuditService

DEFAULT_MAX_NODES = 250
DEFAULT_MAX_EDGES = 500


class IntelligenceGraphService:
    """Builds bounded, deduplicated, provenance-linked graphs from PostgreSQL records."""

    def __init__(self, db: Session) -> None:
        self._db = db
        self._audit = AuditService(db)

    def build_case_graph(
        self,
        *,
        case_id: uuid.UUID,
        indicator_type: str | None = None,
        relationship_type: str | None = None,
        review_status: str | None = None,
        min_confidence: float = 0.0,
        max_confidence: float = 1.0,
        max_nodes: int = DEFAULT_MAX_NODES,
        max_edges: int = DEFAULT_MAX_EDGES,
    ) -> GraphResponse:
        case = self._db.get(Case, case_id)
        if case is None:
            raise NotFoundError("Case not found.")

        # Batch-load all case-scoped records (avoids N+1 queries and prevents cross-case leakage).
        conversations = list(
            self._db.scalars(
                select(Conversation).where(Conversation.case_id == case_id)
            ).all()
        )
        conv_ids = [c.id for c in conversations]
        acct_ids = sorted({c.connected_account_id for c in conversations})

        accounts = (
            list(
                self._db.scalars(
                    select(ConnectedAccount).where(ConnectedAccount.id.in_(acct_ids))
                ).all()
            )
            if acct_ids
            else []
        )
        messages = (
            list(
                self._db.scalars(
                    select(Message)
                    .where(Message.conversation_id.in_(conv_ids))
                    .order_by(Message.sent_at.asc())
                ).all()
            )
            if conv_ids
            else []
        )
        ind_stmt = select(Indicator).where(Indicator.case_id == case_id)
        if indicator_type:
            ind_stmt = ind_stmt.where(Indicator.indicator_type == indicator_type.strip().lower())
        indicators = list(self._db.scalars(ind_stmt).all())
        ind_ids = {i.id for i in indicators}

        sources = (
            list(
                self._db.scalars(
                    select(IndicatorSource).where(IndicatorSource.indicator_id.in_(ind_ids))
                ).all()
            )
            if ind_ids
            else []
        )
        rel_stmt = select(Relationship).where(
            Relationship.case_id == case_id,
            Relationship.confidence_score >= min_confidence,
            Relationship.confidence_score <= max_confidence,
        )
        if relationship_type:
            rel_stmt = rel_stmt.where(Relationship.relationship_type == relationship_type.strip())
        if review_status:
            rel_stmt = rel_stmt.where(Relationship.review_status == review_status.strip().lower())
        relationships = list(self._db.scalars(rel_stmt).all())

        profiles = list(
            self._db.scalars(select(Profile).where(Profile.case_id == case_id)).all()
        )
        prof_ids = [p.id for p in profiles]
        prof_links = (
            list(
                self._db.scalars(
                    select(ProfileIndicator).where(ProfileIndicator.profile_id.in_(prof_ids))
                ).all()
            )
            if prof_ids
            else []
        )
        evidences = list(
            self._db.scalars(select(Evidence).where(Evidence.case_id == case_id)).all()
        )

        # Deduplicated node/edge registries.
        nodes_map: dict[str, GraphNode] = {}
        edges_map: dict[str, GraphEdge] = {}
        truncated = False

        def _add_node(node: GraphNode) -> bool:
            nonlocal truncated
            if node.id in nodes_map:
                return True
            if len(nodes_map) >= max_nodes:
                truncated = True
                return False
            nodes_map[node.id] = node
            return True

        def _add_edge(edge: GraphEdge) -> bool:
            nonlocal truncated
            if edge.id in edges_map:
                return True
            if edge.source not in nodes_map or edge.target not in nodes_map:
                return False
            if len(edges_map) >= max_edges:
                truncated = True
                return False
            edges_map[edge.id] = edge
            return True

        # 1. Case node
        case_nid = f"case:{case.id}"
        _add_node(
            GraphNode(
                id=case_nid,
                node_type="case",
                label=case.case_reference,
                source_table="cases",
                source_id=str(case.id),
                metadata={"title": case.title, "status": case.status, "priority": case.priority},
            )
        )

        # 2. Connected accounts & conversations
        for acct in accounts:
            _add_node(
                GraphNode(
                    id=f"account:{acct.id}",
                    node_type="connected_account",
                    label=acct.display_name,
                    source_table="connected_accounts",
                    source_id=str(acct.id),
                    metadata={"status": acct.connection_status},
                )
            )

        for conv in conversations:
            conv_nid = f"conversation:{conv.id}"
            _add_node(
                GraphNode(
                    id=conv_nid,
                    node_type="conversation",
                    label=conv.external_conversation_id,
                    source_table="conversations",
                    source_id=str(conv.id),
                    metadata={"status": conv.conversation_status},
                )
            )
            _add_edge(
                GraphEdge(
                    id=f"edge:conv_case:{conv.id}",
                    source=conv_nid,
                    target=case_nid,
                    edge_type="belongs_to_case",
                    label="belongs to",
                    source_table="conversations",
                    source_id=str(conv.id),
                )
            )
            _add_edge(
                GraphEdge(
                    id=f"edge:conv_acct:{conv.id}",
                    source=conv_nid,
                    target=f"account:{conv.connected_account_id}",
                    edge_type="uses_account",
                    label="uses account",
                    source_table="conversations",
                    source_id=str(conv.id),
                )
            )

        # 3. Messages
        for msg in messages:
            msg_nid = f"message:{msg.id}"
            _add_node(
                GraphNode(
                    id=msg_nid,
                    node_type="message",
                    label=msg.external_message_id,
                    source_table="messages",
                    source_id=str(msg.id),
                    metadata={
                        "sender_type": msg.sender_type,
                        "sent_at": msg.sent_at.isoformat(),
                    },
                )
            )
            _add_edge(
                GraphEdge(
                    id=f"edge:msg_conv:{msg.id}",
                    source=msg_nid,
                    target=f"conversation:{msg.conversation_id}",
                    edge_type="belongs_to_conversation",
                    label="in conversation",
                    source_table="messages",
                    source_id=str(msg.id),
                )
            )

        # 4. Indicators & source links
        for ind in indicators:
            _add_node(
                GraphNode(
                    id=f"indicator:{ind.id}",
                    node_type="indicator",
                    label=f"{ind.indicator_type}: {ind.display_value}",
                    source_table="indicators",
                    source_id=str(ind.id),
                    metadata={
                        "indicator_type": ind.indicator_type,
                        "display_value": ind.display_value,
                        "classification": ind.classification,
                        "verification_status": ind.verification_status,
                        "confidence_score": ind.confidence_score,
                        "extracted_by_agent": ind.extracted_by_agent,
                        "created_at": ind.created_at.isoformat(),
                    },
                )
            )

        for src in sources:
            _add_edge(
                GraphEdge(
                    id=f"edge:ind_msg:{src.id}",
                    source=f"indicator:{src.indicator_id}",
                    target=f"message:{src.message_id}",
                    edge_type="extracted_from",
                    label="extracted from",
                    source_table="indicator_sources",
                    source_id=str(src.id),
                    metadata={"extraction_method": src.extraction_method},
                )
            )

        # 5. Evidence records
        for ev in evidences:
            ev_nid = f"evidence:{ev.id}"
            _add_node(
                GraphNode(
                    id=ev_nid,
                    node_type="evidence",
                    label=ev.file_name,
                    source_table="evidence",
                    source_id=str(ev.id),
                    metadata={
                        "evidence_type": ev.evidence_type,
                        "integrity_status": ev.integrity_status,
                        "sha256_hash": ev.sha256_hash,
                    },
                )
            )
            if ev.message_id is not None:
                _add_edge(
                    GraphEdge(
                        id=f"edge:ev_msg:{ev.id}",
                        source=ev_nid,
                        target=f"message:{ev.message_id}",
                        edge_type="supports_message",
                        label="supports",
                        source_table="evidence",
                        source_id=str(ev.id),
                    )
                )
            else:
                _add_edge(
                    GraphEdge(
                        id=f"edge:ev_case:{ev.id}",
                        source=ev_nid,
                        target=case_nid,
                        edge_type="attached_to_case",
                        label="evidence of",
                        source_table="evidence",
                        source_id=str(ev.id),
                    )
                )

        # 6. Profiles & associations
        for prof in profiles:
            _add_node(
                GraphNode(
                    id=f"profile:{prof.id}",
                    node_type="profile",
                    label=prof.display_name,
                    source_table="profiles",
                    source_id=str(prof.id),
                    metadata={
                        "profile_type": prof.profile_type,
                        "verification_status": prof.verification_status,
                        "confidence_score": prof.confidence_score,
                        "summary": prof.summary,
                    },
                )
            )

        for link in prof_links:
            if link.indicator_id not in ind_ids:
                continue
            _add_edge(
                GraphEdge(
                    id=f"edge:prof_ind:{link.profile_id}:{link.indicator_id}",
                    source=f"profile:{link.profile_id}",
                    target=f"indicator:{link.indicator_id}",
                    edge_type="associated_with_profile",
                    label="associated lead",
                    review_status=link.association_status,
                    source_table="profile_indicators",
                    source_id=f"{link.profile_id}:{link.indicator_id}",
                )
            )

        # 7. Intra-case indicator relationships
        exact_matches = 0
        similarity_candidates = 0
        contradictions_count = 0
        pending_reviews = 0
        for rel in relationships:
            if rel.match_type in {MatchType.EXACT.value, MatchType.NORMALIZED_EXACT.value}:
                exact_matches += 1
            elif rel.match_type == MatchType.POSSIBLE_SIMILARITY.value:
                similarity_candidates += 1
            elif rel.match_type == MatchType.CONTRADICTORY.value:
                contradictions_count += 1
            if rel.review_status in {
                ReviewStatus.PENDING_REVIEW.value,
                ReviewStatus.NEEDS_REVISION.value,
            }:
                pending_reviews += 1
            _add_edge(
                GraphEdge(
                    id=f"edge:rel:{rel.id}",
                    source=f"indicator:{rel.source_indicator_id}",
                    target=f"indicator:{rel.target_indicator_id}",
                    edge_type=rel.relationship_type,
                    label=rel.match_type.replace("_", " "),
                    match_type=rel.match_type,
                    review_status=rel.review_status,
                    confidence_score=rel.confidence_score,
                    source_table="relationships",
                    source_id=str(rel.id),
                    metadata={"explanation": rel.explanation},
                )
            )

        summary = GraphSummary(
            total_nodes=len(nodes_map),
            total_edges=len(edges_map),
            indicators_count=len(indicators),
            conversations_count=len(conversations),
            exact_matches=exact_matches,
            similarity_candidates=similarity_candidates,
            contradictions_count=contradictions_count,
            pending_reviews=pending_reviews,
            truncated=truncated,
        )
        return GraphResponse(
            case_id=case_id,
            summary=summary,
            nodes=list(nodes_map.values()),
            edges=list(edges_map.values()),
        )

    def get_indicator_sources(self, indicator_id: uuid.UUID) -> list[IndicatorSourceDetail]:
        rows = self._db.execute(
            select(IndicatorSource, Message)
            .join(Message, IndicatorSource.message_id == Message.id)
            .where(IndicatorSource.indicator_id == indicator_id)
            .order_by(Message.sent_at.asc())
        ).all()
        return [
            IndicatorSourceDetail(
                id=src.id,
                indicator_id=src.indicator_id,
                message_id=src.message_id,
                conversation_id=msg.conversation_id,
                source_excerpt=src.source_excerpt,
                extraction_method=src.extraction_method,
                message_sent_at=msg.sent_at,
                sender_type=msg.sender_type,
                created_at=src.created_at,
            )
            for src, msg in rows
        ]

    def get_relationship_detail(self, relationship_id: uuid.UUID) -> RelationshipDetailResponse:
        rel = self._db.get(Relationship, relationship_id)
        if rel is None:
            raise NotFoundError("Relationship not found.")
        src_ind = self._db.get(Indicator, rel.source_indicator_id)
        tgt_ind = self._db.get(Indicator, rel.target_indicator_id)
        supporting = (
            self.get_indicator_sources(rel.source_indicator_id)
            + self.get_indicator_sources(rel.target_indicator_id)
        )
        approvals = list(
            self._db.scalars(
                select(Approval)
                .where(Approval.relationship_id == rel.id)
                .order_by(Approval.requested_at.desc())
            ).all()
        )
        contradicting = (
            [rel.explanation] if rel.match_type == MatchType.CONTRADICTORY.value else []
        )
        return RelationshipDetailResponse(
            id=rel.id,
            case_id=rel.case_id,
            source_indicator_id=rel.source_indicator_id,
            target_indicator_id=rel.target_indicator_id,
            source_display_value=src_ind.display_value if src_ind else "",
            target_display_value=tgt_ind.display_value if tgt_ind else "",
            source_indicator_type=src_ind.indicator_type if src_ind else "",
            target_indicator_type=tgt_ind.indicator_type if tgt_ind else "",
            relationship_type=rel.relationship_type,
            match_type=rel.match_type,
            confidence_score=rel.confidence_score,
            explanation=rel.explanation,
            review_status=rel.review_status,
            created_by_agent=rel.created_by_agent,
            created_at=rel.created_at,
            reviewed_at=rel.reviewed_at,
            reviewed_by=rel.reviewed_by,
            supporting_sources=supporting,
            contradicting_evidence=contradicting,
            review_history=[
                {
                    "id": str(a.id),
                    "approval_status": a.approval_status,
                    "reviewed_by": str(a.reviewed_by) if a.reviewed_by else None,
                    "review_comment": a.review_comment,
                    "reviewed_at": a.reviewed_at.isoformat() if a.reviewed_at else None,
                }
                for a in approvals
            ],
        )

    def run_cross_conversation_correlation(
        self,
        *,
        case_id: uuid.UUID,
        actor_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> CorrelationExecutionResponse:
        """Correlate persisted indicators across all conversations inside one case."""
        if self._db.get(Case, case_id) is None:
            raise NotFoundError("Case not found.")

        rows = self._db.execute(
            select(Indicator, IndicatorSource)
            .join(IndicatorSource, IndicatorSource.indicator_id == Indicator.id)
            .where(Indicator.case_id == case_id)
        ).all()

        # Build indicator records keyed by (type, normalized, message_id).
        payload: list[dict[str, Any]] = []
        key_to_id: dict[str, uuid.UUID] = {}
        for ind, src in rows:
            full_key = f"{ind.indicator_type}:{ind.normalized_value}:{src.message_id}"
            key_to_id[full_key] = ind.id
            payload.append(
                {
                    "indicator_type": ind.indicator_type,
                    "normalized_value": ind.normalized_value,
                    "display_value": ind.display_value,
                    "source_message_id": str(src.message_id),
                }
            )

        agent = IntelligenceCorrelationAgent()
        output, _ = agent.correlate(payload)

        persisted = 0
        for cand in output.candidates:
            src_id = key_to_id.get(cand.source_indicator_key)
            tgt_id = key_to_id.get(cand.target_indicator_key)
            if not src_id or not tgt_id or src_id == tgt_id:
                continue
            existing = self._db.scalar(
                select(Relationship).where(
                    Relationship.case_id == case_id,
                    Relationship.source_indicator_id == src_id,
                    Relationship.target_indicator_id == tgt_id,
                    Relationship.relationship_type == cand.relationship_type,
                )
            )
            if existing is not None:
                continue
            self._db.add(
                Relationship(
                    case_id=case_id,
                    source_indicator_id=src_id,
                    target_indicator_id=tgt_id,
                    relationship_type=cand.relationship_type,
                    match_type=cand.match_type.value,
                    confidence_score=cand.confidence_score,
                    explanation=cand.explanation,
                    review_status=ReviewStatus.PENDING_REVIEW.value,
                    created_by_agent=f"{agent.agent_name}@{agent.agent_version}",
                )
            )
            persisted += 1

        corr_run = CorrelationRun(
            case_id=case_id,
            agent_version=agent.agent_version,
            execution_status=ExecutionStatus.SUCCEEDED.value,
            completed_at=datetime.now(UTC),
            result_summary={
                "candidates_evaluated": len(output.candidates),
                "relationships_persisted": persisted,
                "exact_matches": output.exact_matches,
                "similarity_candidates": output.similarity_candidates,
                "contradictions_detected": output.contradictions_detected,
            },
        )
        self._db.add(corr_run)
        self._audit.record(
            action="intelligence.correlate",
            actor_user_id=actor_id,
            case_id=case_id,
            resource_type="correlation_run",
            resource_id=str(corr_run.id),
            ip_address=ip_address,
            metadata={"relationships_persisted": persisted},
        )
        self._db.commit()
        self._db.refresh(corr_run)
        return CorrelationExecutionResponse(
            correlation_run_id=corr_run.id,
            case_id=case_id,
            agent_version=agent.agent_version,
            candidates_evaluated=len(output.candidates),
            relationships_persisted=persisted,
            exact_matches=output.exact_matches,
            similarity_candidates=output.similarity_candidates,
            contradictions_detected=output.contradictions_detected,
        )
