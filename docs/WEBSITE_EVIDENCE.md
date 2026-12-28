# Website Evidence Capture

Captured DOM structures are stored through the existing `EvidenceService.upload_evidence()` abstraction (`backend/app/services/website_service.py`) with SHA-256 digests, opaque storage keys, and `audit_logs` records, linked to `website_extractions.evidence_id`.
