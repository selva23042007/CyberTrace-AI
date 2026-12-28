# AI Security & Prompt Injection Protection

All external messages, transcripts, and uploaded documents are treated strictly as **untrusted data**, never as instructions to any AI component.

## Controls Implemented

- **Structural separation** (`backend/app/agents/guards/prompt_builder.py`): System instructions and untrusted data envelopes (`<<<UNTRUSTED_DATA_<token>>>>`) are separated in every `LLMRequest`.
- **Delimiter neutralization & NFKC normalization** (`backend/app/security/untrusted.py`): Control characters are stripped, inputs are length-bounded, and embedded `<<<` / `>>>` markers are neutralized.
- **Risk flagging for audit**: Heuristic patterns (`ignore_instructions`, `system_prompt_probe`, `role_spoofing`, `tool_override`) are flagged and recorded in `agent_runs.output_data.risk_flags` and `audit_logs`.
- **No autonomous tools**: Agents cannot execute SQL, shell commands, filesystem operations, or HTTP calls. All DB writes occur strictly in validated backend services (`AIOrchestrationService`).
- **RBAC + nested case authorization**: Every `/api/ai/*` route enforces `authorize_nested_case_resource()` and granular permissions (`indicators.read`, `indicators.manage`, `relationships.read`, `relationships.review`, `profiles.read`).
- **Message & evidence immutability**: Original `messages` and `evidence` records are never overwritten by AI runs.
- **Mandatory human-in-the-loop review**: Every run creates a pending `approvals` record; relationships and indicators require explicit authorized review.
