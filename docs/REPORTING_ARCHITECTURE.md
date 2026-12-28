# Reporting Architecture

CyberTrace AI reuses the existing `reports` PostgreSQL table (`backend/app/models/reporting.py`) and `EvidenceStorageBackend` abstraction to store generated artifacts (`pdf`, `xlsx`, `csv_*`, `evidence_bundle`) with canonical `snapshot_sha256` and artifact `sha256_hash`. Every lifecycle event is recorded in `audit_logs`.
