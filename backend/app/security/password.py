"""Secure password hashing and verification using Argon2id."""

from __future__ import annotations

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings


def _get_hasher() -> PasswordHasher:
    settings = get_settings()
    return PasswordHasher(
        time_cost=settings.argon2_time_cost,
        memory_cost=settings.argon2_memory_cost_kib,
        parallelism=settings.argon2_parallelism,
        type=Type.ID,
    )


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password with Argon2id and a unique random salt."""
    if not plain_password:
        raise ValueError("Password must not be empty.")
    return _get_hasher().hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash safely."""
    if not plain_password or not password_hash:
        return False
    try:
        return _get_hasher().verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """Return True if stored hash parameters are weaker than current policy."""
    try:
        return _get_hasher().check_needs_rehash(password_hash)
    except InvalidHashError:
        return True
