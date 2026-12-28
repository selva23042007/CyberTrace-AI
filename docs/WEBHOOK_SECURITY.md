# Webhook Security

- **Telegram**: Constant-time comparison of `X-Telegram-Bot-Api-Secret-Token` against `TELEGRAM_WEBHOOK_SECRET`.
- **WhatsApp**: Constant-time HMAC-SHA256 verification of raw request body against `X-Hub-Signature-256`.
- **Idempotency**: Inbound events persist into `connector_events` with unique `(connected_account_id, external_event_id)` constraints.
- **No secret leakage**: Status and event APIs never emit tokens or raw credentials.
