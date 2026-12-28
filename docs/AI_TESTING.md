# AI Engine Testing Strategy

Automated tests live in `backend/tests/integration/test_task05_ai_engine_pg.py` and run against the isolated PostgreSQL test database (`cybertrace_test`).

## Mock vs Real LLM Distinction

- **Deterministic mock tests** inject `DeterministicMockLLMProvider` via `set_llm_provider_override()`. Every persisted `agent_runs.output_data` row records `"provider": "mock_deterministic"` and `"is_mock": true`.
- **Fail-closed unconfigured test** clears the override and asserts `GET /api/v1/ai/provider/status` reports `is_configured: false` and `POST /api/v1/ai/cases/{case_id}/analyze` returns `503 Service Unavailable`.
- **Real LLM execution** is currently **UNVERIFIED** because no external LLM API key is configured in this environment.

## Scenarios Covered

1. Provider status & fail-closed behavior (`503` + failed `agent_runs` record).
2. Full 4-agent LangGraph execution order & metadata capture.
3. Multi-indicator extraction (name, email, phone, UPI, website, domain) with verbatim source-message linking.
4. Exact matching, weak similarity, and contradiction preservation.
5. Non-accusatory, evidence-linked profile lead generation.
6. Prompt-injection risk flagging & immutability of original messages.
7. Idempotent retry persistence (zero duplicate indicators, sources, or relationships).
8. Human review workflow for relationships and indicators + PostgreSQL audit logging.
9. Cross-case IDOR & unauthorized AI execution protection (`401`/`403`/`404`).
