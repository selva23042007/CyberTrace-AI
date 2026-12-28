# Message Normalization

All inbound connector payloads normalize into `NormalizedMessage` (`backend/app/connectors/schemas.py`): `platform`, `connector_id`, `external_message_id`, `external_conversation_id`, `sender_reference`, `message_type`, `content`, `attachment_metadata`, `source_timestamp` (UTC), `received_timestamp` (UTC), `event_metadata`, and `test_data_flag`.
