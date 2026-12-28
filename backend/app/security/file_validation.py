"""Evidence upload validation: allowlist, size limit, safe filename, and magic-byte checks."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import PurePath

from app.core.exceptions import AppError

ALLOWED_MIME_TYPES: frozenset[str] = frozenset(
    {
        "text/plain",
        "application/json",
        "text/csv",
        "application/pdf",
        "image/png",
        "image/jpeg",
        "image/webp",
    }
)

EXT_TO_MIME: dict[str, str] = {
    ".txt": "text/plain",
    ".log": "text/plain",
    ".json": "application/json",
    ".csv": "text/csv",
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


@dataclass(frozen=True)
class ValidatedEvidenceFile:
    safe_filename: str
    mime_type: str
    size_bytes: int


def sanitize_filename(raw_name: str) -> str:
    """Strip directory components and unsafe characters from user-supplied filenames."""
    base = PurePath(raw_name.replace("\\", "/")).name.strip()
    if not base or base in {".", ".."}:
        raise AppError("Invalid evidence filename.", code="INVALID_FILENAME")
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    if not cleaned:
        raise AppError("Filename contains no valid characters.", code="INVALID_FILENAME")
    return cleaned[:200]


def _verify_file_signature(data: bytes, mime_type: str) -> None:
    """Validate file magic bytes / structure rather than trusting client MIME or extension."""
    if not data:
        raise AppError("Empty evidence files are not permitted.", code="EMPTY_FILE")

    if mime_type == "application/pdf":
        if not data.startswith(b"%PDF-"):
            raise AppError(
                "File content signature does not match application/pdf.",
                code="MIME_SIGNATURE_MISMATCH",
            )
    elif mime_type == "image/png":
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise AppError(
                "File content signature does not match image/png.",
                code="MIME_SIGNATURE_MISMATCH",
            )
    elif mime_type == "image/jpeg":
        if not data.startswith(b"\xff\xd8\xff"):
            raise AppError(
                "File content signature does not match image/jpeg.",
                code="MIME_SIGNATURE_MISMATCH",
            )
    elif mime_type == "image/webp":
        if not (len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"):
            raise AppError(
                "File content signature does not match image/webp.",
                code="MIME_SIGNATURE_MISMATCH",
            )
    elif mime_type == "application/json":
        try:
            json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise AppError(
                "File content is not valid UTF-8 JSON.",
                code="MIME_SIGNATURE_MISMATCH",
            ) from exc
    elif mime_type in {"text/plain", "text/csv"}:
        # Reject binary executables / NUL-containing payloads masquerading as text.
        if b"\x00" in data[:4096]:
            raise AppError(
                "Binary content rejected for text evidence type.",
                code="MIME_SIGNATURE_MISMATCH",
            )
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise AppError(
                "Text evidence must be valid UTF-8.",
                code="MIME_SIGNATURE_MISMATCH",
            ) from exc


def validate_evidence_upload(
    *,
    filename: str,
    declared_mime_type: str | None,
    data: bytes,
    max_size_bytes: int,
) -> ValidatedEvidenceFile:
    safe_name = sanitize_filename(filename)
    if len(data) == 0:
        raise AppError("Empty evidence files are not permitted.", code="EMPTY_FILE")
    if len(data) > max_size_bytes:
        raise AppError(
            f"Evidence file exceeds maximum allowed size ({max_size_bytes} bytes).",
            code="FILE_TOO_LARGE",
            status_code=413,
        )

    ext = PurePath(safe_name).suffix.lower()
    expected_mime = EXT_TO_MIME.get(ext)
    if expected_mime is None:
        raise AppError(
            f"Unsupported evidence file extension '{ext or '(none)'}'.",
            code="UNSUPPORTED_FILE_TYPE",
        )

    normalized_declared = (declared_mime_type or expected_mime).split(";")[0].strip().lower()
    if normalized_declared not in ALLOWED_MIME_TYPES:
        raise AppError(
            f"MIME type '{normalized_declared}' is not allowed.",
            code="UNSUPPORTED_MIME_TYPE",
        )
    if normalized_declared != expected_mime:
        raise AppError(
            f"Declared MIME type '{normalized_declared}' does not match extension '{ext}'.",
            code="MIME_EXTENSION_MISMATCH",
        )

    _verify_file_signature(data, expected_mime)
    return ValidatedEvidenceFile(
        safe_filename=safe_name,
        mime_type=expected_mime,
        size_bytes=len(data),
    )
