# Evidence Integrity Verification

CyberTrace AI records cryptographic SHA-256 digests for every uploaded evidence artifact and tracks each verification run in `evidence_verifications`.

## 1. Lifecycle Statuses

| Status | Meaning |
| --- | --- |
| `recorded` | Initial SHA-256 hash computed and stored at ingestion time |
| `verified` | Stored bytes re-read and recalculated SHA-256 matched expected digest |
| `mismatch` | Recalculated SHA-256 differed from expected digest (possible tampering or corruption) |
| `unavailable` | Referenced storage object could not be located during verification |

## 2. Verification Workflow

1. Authorized caller invokes `POST /api/v1/evidence/{evidence_id}/verify` (requires `evidence.verify` and case access).
2. `EvidenceService.verify_stored_evidence()` checks storage existence.
   - If missing: sets `integrity_status = "unavailable"`, records a verification row with `verification_result = "error"`, and writes a failure audit event.
   - If present: reads raw bytes, computes SHA-256, compares using constant-time verification (`verify_sha256_digest()`), updates `integrity_status` to `verified` or `mismatch`, inserts an immutable `evidence_verifications` row, and logs `evidence.verify` in `audit_logs`.

## 3. Export Manifest

`GET /api/v1/cases/{case_id}/evidence/export` produces a JSON manifest listing all case evidence metadata and SHA-256 hashes, plus a canonical `manifest_sha256` digest over the serialized items list.

## 4. Important Disclaimer

SHA-256 hashing detects post-ingestion modification of stored bytes. It does **not** independently prove original source authenticity, prevent privileged host tampering, or establish legal chain of custody without external governance, access controls, and immutable archival storage.
