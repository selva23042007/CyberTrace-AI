# Conversation Management REST API

The Conversation Management API provides investigator-controlled synthetic conversation tracking, immutable message provenance, and lifecycle state enforcement.

## 1. Safety & Compliance Principles

- All conversations operate inside authorized sandbox accounts using synthetic test data.
- Original message records are preserved and never silently overwritten by AI summaries.
- Duplicate `external_message_id` values within the same conversation are rejected (`409 Conflict`).
- AI agents cannot override a stopped (`closed`) or `archived` state, nor append messages to stopped/archived conversations.

## 2. Lifecycle Transitions

| Current State | Allowed Targets |
| --- | --- |
| `open` | `paused`, `awaiting_review`, `closed` |
| `paused` | `open`, `closed` |
| `awaiting_review` | `open`, `paused`, `closed` |
| `closed` (stopped) | `archived` |
| `archived` | *(none)* |

Invalid transitions return `409 Conflict` without mutating state or recording false audit events.

## 3. REST API Endpoints

| Method | Path | Permission | Purpose |
| --- | --- | --- | --- |
| `POST` | `/api/v1/cases/{case_id}/conversations` | `conversations.manage` | Create conversation linked to a connected account |
| `GET` | `/api/v1/cases/{case_id}/conversations` | `conversations.read` | Paginated conversation list for a case |
| `GET` | `/api/v1/conversations/{conversation_id}` | `conversations.read` | Retrieve single conversation |
| `PATCH` | `/api/v1/conversations/{conversation_id}` | `conversations.manage` | Controlled status transition |
| `POST` | `/api/v1/conversations/{conversation_id}/pause` | `conversations.pause` | Pause active conversation |
| `POST` | `/api/v1/conversations/{conversation_id}/resume` | `conversations.resume` | Resume paused conversation |
| `POST` | `/api/v1/conversations/{conversation_id}/stop` | `conversations.stop` | Stop conversation (`closed`) |
| `POST` | `/api/v1/conversations/{conversation_id}/archive` | `conversations.manage` | Archive a stopped conversation |
| `GET` | `/api/v1/conversations/{conversation_id}/messages` | `conversations.read` | Chronological paginated message timeline |
| `POST` | `/api/v1/conversations/{conversation_id}/messages` | `conversations.manage` | Append preserved synthetic message |
| `GET` | `/api/v1/messages/{message_id}` | `conversations.read` | Retrieve single preserved message |

Every endpoint enforces `authorize_nested_case_resource()` and logs state transitions to both `conversation_events` and `audit_logs`.
