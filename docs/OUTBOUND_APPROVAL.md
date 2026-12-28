# Outbound Message Approval Workflow

AI agents may **never** send external messages directly.

1. `POST /api/v1/connectors/messages/{message_id}/approve` or `/reject` (requires `relationships.review` and case access).
2. `POST /api/v1/connectors/messages/{message_id}/send` (requires `conversations.manage`, case access, an active non-stopped conversation, and a prior `approved` decision).
3. All decisions and send attempts are recorded in `approvals` and `audit_logs`.
