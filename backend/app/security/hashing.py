"""Evidence integrity hashing utilities using SHA-256."""

from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path
from typing import Any

CHUNK_SIZE = 65536


def sha256_bytes(data: bytes) -> str:
    """Compute lowercase hexadecimal SHA-256 digest for raw bytes."""
    return hashlib.sha256(data).hexdigest()


def sha256_canonical_json(payload: dict[str, Any] | list[Any]) -> str:
    """Compute deterministic SHA-256 digest for JSON evidence manifests."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return sha256_bytes(canonical.encode("utf-8"))


def sha256_file(path: Path) -> str:
    """Stream a file to compute its SHA-256 digest without loading it into RAM."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def verify_sha256_digest(actual_digest: str, expected_digest: str) -> bool:
    """Constant-time digest comparison to avoid timing side-channels."""
    if not actual_digest or not expected_digest:
        return False
    return hmac.compare_digest(actual_digest.strip().lower(), expected_digest.strip().lower())
