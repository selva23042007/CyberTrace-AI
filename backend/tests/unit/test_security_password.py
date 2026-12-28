"""Unit tests for Argon2id password hashing."""

from __future__ import annotations

import pytest

from app.security.password import hash_password, verify_password


def test_argon2id_hash_and_verify_roundtrip() -> None:
    hashed = hash_password("StrongTestPass!42")
    assert hashed.startswith("$argon2id$")
    assert verify_password("StrongTestPass!42", hashed) is True
    assert verify_password("WrongPassword!42", hashed) is False


def test_hash_salts_are_unique() -> None:
    h1 = hash_password("SamePassword!42")
    h2 = hash_password("SamePassword!42")
    assert h1 != h2


def test_empty_password_rejected() -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        hash_password("")
    assert verify_password("", "$argon2id$invalid") is False
