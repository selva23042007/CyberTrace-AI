# Connector Architecture

CyberTrace AI uses a modular, sandbox-enforcing connector framework (`backend/app/connectors/`) with a centralized `ConnectorRegistry`.

- **Base Contract** (`base.py`): `initialize()`, `validate_configuration()`, `connect()`, `disconnect()`, `get_status()`, `receive_event()`, `normalize_message()`, `send_message()`, `health_check()`.
- **Registered Connectors**: `synthetic` (operational test harness), `telegram` (official Bot API adapter), `whatsapp` (official Meta Business Cloud API adapter), plus explicit `not_created` stubs for `facebook_messenger`, `instagram_messaging`, and `x`.
- **Lifecycle States**: `not_created`, `not_configured`, `awaiting_authorization`, `configured`, `connected`, `disconnected`, `error`, `unavailable`.
