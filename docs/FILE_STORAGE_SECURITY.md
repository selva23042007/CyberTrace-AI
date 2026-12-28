# File Storage Security

This document describes how CyberTrace AI stores and serves uploaded evidence bytes safely.

## 1. Storage Abstraction

`backend/app/services/storage.py` defines the `EvidenceStorageBackend` protocol:

- `put_bytes(data: bytes) -> str`
- `get_bytes(storage_key: str) -> bytes`
- `exists(storage_key: str) -> bool`

The default development implementation (`LocalEvidenceStorage`) decouples API routes and services from filesystem details so an AWS S3-compatible backend can be plugged in via `EVIDENCE_STORAGE_BACKEND` without changing route handlers.

## 2. Path Traversal & Overwrite Protection

- Keys are generated strictly server-side as `YYYY/<uuid4_hex>.bin`.
- User-supplied filenames are **never** used as storage paths.
- `_safe_resolve()` rejects empty keys, `..`, leading `/` or `\`, and verifies `candidate.relative_to(self._root)`.
- `put_bytes()` opens files in exclusive creation mode (`"xb"`), preventing silent overwrites of existing evidence artifacts.

## 3. Upload & Download Hardening

- Uploads pass `validate_evidence_upload()` before storage write: allowlist, size limit, extension/MIME match, and content signature verification.
- Downloads set `Content-Disposition: attachment; filename="<sanitized>"`, `X-Content-Type-Options: nosniff`, and `X-Evidence-SHA256: <digest>`.
- Uploaded evidence is never executed or rendered inline from the API origin.
- Physical storage locations are omitted from API response schemas.
