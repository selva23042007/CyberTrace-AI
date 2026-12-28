"""LangGraph multi-agent orchestration workflow for CyberTrace AI.

Pipeline:
  START -> input_validation -> conversation_agent -> extraction_agent
        -> correlation_agent -> profiling_agent -> validation_and_linking
        -> investigator_review -> END
"""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agents.base import LLMProvider
from app.agents.conversation_agent import ConversationManagementAgent
from app.agents.correlation_agent import IntelligenceCorrelationAgent
from app.agents.extraction_agent import InformationExtractionAgent
from app.agents.orchestration.state import InvestigationWorkflowState, WorkflowStatus
from app.agents.profiling_agent import ProfilingAndReportingAgent


def build_investigation_graph(provider: LLMProvider):  # type: ignore[no-untyped-def]
    """Compile a LangGraph StateGraph executing the four specialized agents."""
    conv_agent = ConversationManagementAgent(provider)
    extract_agent = InformationExtractionAgent(provider)
    corr_agent = IntelligenceCorrelationAgent()
    profile_agent = ProfilingAndReportingAgent()

    def input_validation(state: InvestigationWorkflowState) -> dict[str, Any]:
        errors = list(state.get("validation_errors", []))
        if not state.get("case_id"):
            errors.append("Missing required case_id.")
        if not state.get("synthetic_environment", True):
            errors.append("Workflow restricted to authorized synthetic environments.")
        if not provider.is_configured:
            errors.append("LLM provider is not configured (fail-closed policy).")
        if errors:
            return {
                "validation_errors": errors,
                "workflow_status": WorkflowStatus.FAILED.value,
            }
        return {
            "validation_errors": [],
            "provider_name": provider.provider_name,
            "is_mock_execution": provider.is_mock,
            "workflow_status": WorkflowStatus.VALIDATED.value,
        }

    def route_after_validation(state: InvestigationWorkflowState) -> str:
        if state.get("workflow_status") == WorkflowStatus.FAILED.value:
            return END
        return "conversation_agent"

    async def conversation_node(state: InvestigationWorkflowState) -> dict[str, Any]:
        messages = state.get("message_references", [])
        output, meta, flags = await conv_agent.run(messages)
        exec_meta = list(state.get("agent_execution_metadata", []))
        exec_meta.append(meta)
        risk_flags = list(state.get("risk_flags", []))
        risk_flags.extend(flags)
        return {
            "conversation_context": output.model_dump(mode="json"),
            "agent_execution_metadata": exec_meta,
            "risk_flags": sorted(set(risk_flags)),
            "workflow_status": WorkflowStatus.RUNNING.value,
        }

    async def extraction_node(state: InvestigationWorkflowState) -> dict[str, Any]:
        messages = state.get("message_references", [])
        output, meta, flags = await extract_agent.run(messages)
        exec_meta = list(state.get("agent_execution_metadata", []))
        exec_meta.append(meta)
        risk_flags = list(state.get("risk_flags", []))
        risk_flags.extend(flags)
        indicators = [ind.model_dump(mode="json") for ind in output.indicators]
        sources = [
            {
                "indicator_key": f"{i['indicator_type']}:{i['normalized_value']}",
                "message_id": i["source_message_id"],
                "source_excerpt": i["source_excerpt"],
                "extraction_method": i["extraction_method"],
            }
            for i in indicators
        ]
        return {
            "extracted_indicators": indicators,
            "indicator_sources": sources,
            "agent_execution_metadata": exec_meta,
            "risk_flags": sorted(set(risk_flags)),
        }

    def correlation_node(state: InvestigationWorkflowState) -> dict[str, Any]:
        indicators = state.get("extracted_indicators", [])
        output, meta = corr_agent.correlate(indicators)
        exec_meta = list(state.get("agent_execution_metadata", []))
        exec_meta.append(meta)
        return {
            "correlation_candidates": [c.model_dump(mode="json") for c in output.candidates],
            "agent_execution_metadata": exec_meta,
        }

    def profiling_node(state: InvestigationWorkflowState) -> dict[str, Any]:
        lead, meta = profile_agent.generate_lead(
            case_id=str(state.get("case_id", "")),
            run_id=str(state.get("run_id", "00000000")),
            messages=state.get("message_references", []),
            conversation_context=state.get("conversation_context", {}),
            indicators=state.get("extracted_indicators", []),
            correlations=state.get("correlation_candidates", []),
            evidence_references=state.get("evidence_references", []),
        )
        exec_meta = list(state.get("agent_execution_metadata", []))
        exec_meta.append(meta)
        return {
            "profiling_results": lead.model_dump(mode="json"),
            "agent_execution_metadata": exec_meta,
        }

    def validation_and_linking(state: InvestigationWorkflowState) -> dict[str, Any]:
        valid_msg_ids = {str(m["message_id"]) for m in state.get("message_references", [])}
        errors = list(state.get("validation_errors", []))
        verified_indicators = []
        for ind in state.get("extracted_indicators", []):
            if str(ind.get("source_message_id")) not in valid_msg_ids:
                errors.append(
                    f"Dropped indicator without valid source message: {ind.get('display_value')}"
                )
                continue
            verified_indicators.append(ind)
        return {
            "extracted_indicators": verified_indicators,
            "validation_errors": errors,
        }

    def investigator_review(state: InvestigationWorkflowState) -> dict[str, Any]:
        review_reqs = list(state.get("review_requirements", []))
        conv_ctx = state.get("conversation_context", {})
        if conv_ctx.get("requires_investigator_approval", True):
            review_reqs.append("conversation_follow_up_approval")
        if state.get("correlation_candidates"):
            review_reqs.append("relationship_candidate_review")
        if state.get("profiling_results"):
            review_reqs.append("profile_lead_verification")
        if state.get("risk_flags"):
            review_reqs.append("untrusted_input_risk_review")
        return {
            "review_requirements": sorted(set(review_reqs)),
            "investigator_approval": {
                "status": "pending_review",
                "approved_by": None,
            },
            "workflow_status": WorkflowStatus.AWAITING_REVIEW.value,
        }

    graph = StateGraph(InvestigationWorkflowState)
    graph.add_node("input_validation", input_validation)
    graph.add_node("conversation_agent", conversation_node)
    graph.add_node("extraction_agent", extraction_node)
    graph.add_node("correlation_agent", correlation_node)
    graph.add_node("profiling_agent", profiling_node)
    graph.add_node("validation_and_linking", validation_and_linking)
    graph.add_node("investigator_review", investigator_review)

    graph.add_edge(START, "input_validation")
    graph.add_conditional_edges(
        "input_validation",
        route_after_validation,
        {"conversation_agent": "conversation_agent", END: END},
    )
    graph.add_edge("conversation_agent", "extraction_agent")
    graph.add_edge("extraction_agent", "correlation_agent")
    graph.add_edge("correlation_agent", "profiling_agent")
    graph.add_edge("profiling_agent", "validation_and_linking")
    graph.add_edge("validation_and_linking", "investigator_review")
    graph.add_edge("investigator_review", END)
    return graph.compile()
