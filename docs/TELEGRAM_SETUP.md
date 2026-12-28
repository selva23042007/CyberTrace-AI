# Telegram Bot API Setup

1. Create a bot with `@BotFather`.
2. Configure environment variables (never commit `.env`):
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_WEBHOOK_SECRET`
   - `TELEGRAM_ALLOWED_CHAT_IDS` (comma-separated consenting test chat IDs only)
3. Point Telegram webhook to `POST /api/v1/connectors/telegram/webhook` with matching `secret_token`.
4. Outbound messages require investigator approval and an allowlisted chat ID.
