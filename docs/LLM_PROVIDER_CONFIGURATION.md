# LLM Provider Configuration

CyberTrace AI uses a provider-independent `LLMProvider` protocol (`backend/app/agents/base.py`).

## 1. Environment Variables

| Variable | Purpose | Default |
| --- | --- | --- |
| `LLM_PROVIDER` | `none`, `openai`, `anthropic`, `gemini`, `ollama`, `custom` | `none` |
| `LLM_MODEL` | Target model identifier | `""` |
| `LLM_API_KEY` | Provider credential (never committed or logged) | `""` |
| `LLM_TIMEOUT_SECONDS` | Per-invocation timeout | `30` |
| `LLM_MAX_TOKENS` | Output token cap | `1024` |
| `LLM_TEMPERATURE` | Sampling temperature | `0.1` |

## 2. Fail-Closed Policy

- When no real API key is configured, the FastAPI application starts normally.
- `GET /api/v1/ai/provider/status` honestly reports `is_configured: false`, `is_mock: false`.
- `POST /api/v1/ai/cases/{case_id}/analyze` returns `503 Service Unavailable` and records a failed `agent_runs` row.
- Production execution **never** silently falls back to `DeterministicMockLLMProvider`.

## 3. Future Adapters

The protocol and factory support attaching OpenAI, Google Gemini, and Anthropic Claude adapters without modifying agent orchestration or API routes.
