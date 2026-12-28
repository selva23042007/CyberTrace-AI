# Enterprise Agentic AI Architecture

CyberTrace AI implements a modular, multi-agent intelligence engine built with **LangGraph**, **Pydantic**, **FastAPI**, and **PostgreSQL**.

## 1. LangGraph Workflow

```
START
  -> input_validation (fails closed if unconfigured or non-synthetic)
  -> conversation_agent (Agent 1: context, contradictions, follow-up suggestions)
  -> extraction_agent (Agent 2: typed indicators + source-message linking)
  -> correlation_agent (Agent 3: exact matches, weak similarities, contradictions)
  -> profiling_agent (Agent 4: cautious, evidence-linked investigation lead)
  -> validation_and_linking (drops any indicator lacking a valid source message)
  -> investigator_review (sets pending_review + required approval gates)
  -> END
```

Implementation: `backend/app/agents/orchestration/workflow.py`.

## 2. Shared Typed State

`InvestigationWorkflowState` (`backend/app/agents/orchestration/state.py`) passes minimal DB references (`case_id`, `conversation_id`, `run_id`, `message_references`, `evidence_references`), structured outputs (`conversation_context`, `extracted_indicators`, `indicator_sources`, `correlation_candidates`, `profiling_results`), audit metadata (`agent_execution_metadata`, `risk_flags`, `validation_errors`), and mandatory approval tracking (`review_requirements`, `investigator_approval`, `workflow_status`).
