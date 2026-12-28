# Intelligence Graph Architecture

CyberTrace AI builds its interactive investigation graph directly from authoritative PostgreSQL records (`backend/app/services/graph_service.py`). Neo4j is intentionally omitted until measured graph-traversal volume warrants a dedicated graph database.

## Node Types
- `case` (`cases`)
- `connected_account` (`connected_accounts`)
- `conversation` (`conversations`)
- `message` (`messages`)
- `indicator` (`indicators`)
- `profile` (`profiles`)
- `evidence` (`evidence`)

## Edge Types
- `belongs_to_case`, `uses_account`, `belongs_to_conversation`
- `extracted_from` (`indicator_sources`)
- `supports_message` / `attached_to_case` (`evidence`)
- `associated_with_profile` (`profile_indicators`)
- Intra-case correlation edges (`relationships`): `exact`, `normalized_exact`, `possible_similarity`, `contradictory`.

Every node and edge carries `source_table` and `source_id`. Graph construction enforces deduplication, size bounds (`max_nodes`, `max_edges`), and strict case-level authorization.
