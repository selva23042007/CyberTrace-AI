# Graph Performance & Scalability

- **Batch loading**: `build_case_graph()` fetches conversations, accounts, messages, indicators, sources, relationships, profiles, and evidence using indexed `WHERE ... IN (...)` queries — avoiding N+1 traversal.
- **Bounded responses**: Default limits are `max_nodes=250` (max `1000`) and `max_edges=500` (max `2000`), setting `summary.truncated=true` when clipped.
- **Filtering & pagination**: `/graph` supports `indicator_type`, `relationship_type`, `review_status`, and confidence-range filters; `/nodes`, `/edges`, and `/correlations` support pagination.
- **Future scaling**: Partitioning, materialized read views, or a dedicated graph store can be introduced only after measured PostgreSQL latency exceeds SLA targets.
