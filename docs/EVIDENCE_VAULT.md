# Evidence Vault Architecture

The CyberTrace AI Evidence Vault manages authorized investigation artifacts with strict validation, opaque storage keys, SHA-256 integrity tracking, and centralized RBAC + case-level authorization.

## 1. Key Security Controls

- **Allowlist validation** (`backend/app/security/file_validation.py`): Only `text/plain`, `application/json`, `text/csv`, `application/pdf`, `image/png`, `image/jpeg`, and `image/webp` are accepted.
- **Size limits**: Configurable via `EVIDENCE_MAX_FILE_SIZE_BYTES` (default 10 MiB). Request body middleware permits `evidence_max_file_size_bytes + 1 MiB` multipart overhead on `/evidence` upload routes only.
- **Magic-byte / content signature checks**: Files are validated against actual signatures (`%PDF-`, PNG, JPEG, WEBP, UTF-8 JSON, NUL-free UTF-8 text/CSV). Extensions and client-supplied `Content-Type` headers are never trusted alone.
- **Safe filenames & opaque storage**: Uploaded names are sanitized (`sanitize_filename`) for display only. Bytes are persisted under opaque UUID keys (`YYYY/<uuid>.bin`) via exclusive write (`"xb"`), preventing path traversal and silent overwrites.
- **No physical path exposure**: `EvidenceResponse` never returns `storage_location`.
- **Nested-case authorization**: All 7 endpoints enforce `authorize_nested_case_resource()` with granular permissions (`evidence.create`, `evidence.read`, `evidence.verify`, `evidence.export`). Cross-case lookups return non-disclosing `404`.
- **Audit logging**: Uploads, downloads, verifications, and manifest exports record immutable `audit_logs` entries.

## 2. REST API Endpoints

| Method | Path | Permission | Purpose |
| --- | --- | --- | --- |
| `POST` | `/api/v1/cases/{case_id}/evidence` | `evidence.create` | Upload, validate, hash, store, and register evidence |
| `GET` | `/api/v1/cases/{case_id}/evidence` | `evidence.read` | Paginated evidence listing for a case |
| `GET` | `/api/v1/cases/{case_id}/evidence/export` | `evidence.export` | Deterministic JSON export manifest with `manifest_sha256` |
| `GET` | `/api/v1/evidence/{evidence_id}` | `evidence.read` | Retrieve evidence metadata (no storage path) |
| `GET` | `/api/v1/evidence/{evidence_id}/download` | `evidence.read` | Download bytes with `X-Evidence-SHA256` and `nosniff` |
| `POST` | `/api/v1/evidence/{evidence_id}/verify` | `evidence.verify` | Recalculate SHA-256 against stored bytes |
| `GET` | `/api/v1/evidence/{evidence_id}/verifications` | `evidence.read` | Retrieve verification history |

All routes are also mounted under `/api`.

## 3. Integrity Limitation Notice

> SHA-256 digests detect post-ingestion byte modification; they do **not** independently guarantee source authenticity, tamper-proof custody, or legal admissibility. Provenance and audit logs must be preserved alongside cryptographic hashes.
