"""Unit tests for SHA-256 evidence integrity hashing."""

from __future__ import annotations

from pathlib import Path

from app.security.hashing import (
    sha256_bytes,
    sha256_canonical_json,
    sha256_file,
    verify_sha256_digest,
)


def test_sha256_bytes_and_verify() -> None:
    digest = sha256_bytes(b"cybertrace-synthetic-evidence")
    assert len(digest) == 64
    assert verify_sha256_digest(digest, digest.upper()) is True
    assert verify_sha256_digest(digest, "0" * 64) is False


def test_canonical_json_is_key_order_independent() -> None:
    d1 = sha256_canonical_json({"b": 2, "a": 1})
    d2 = sha256_canonical_json({"a": 1, "b": 2})
    assert d1 == d2


def test_sha256_file_matches_bytes(tmp_path: Path) -> None:
    sample = b"controlled synthetic artifact payload" * 100
    artifact = tmp_path / "sample.bin"
    artifact.write_bytes(sample)
    assert sha256_file(artifact) == sha256_bytes(sample)
