"""RFC 6238 TOTP MFA helpers and authenticated secret encryption (stdlib only).

Uses Python stdlib (`hmac`, `hashlib`, `base64`, `secrets`, `struct`) so it has
zero unsigned native dependencies. Secrets are encrypted with a SHA-256-derived
keystream + HMAC-SHA256 authentication tag keyed by `JWT_SECRET_KEY`.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

from app.core.config import get_settings

TOTP_PERIOD_SECONDS = 30
TOTP_DIGITS = 6


def generate_totp_secret() -> str:
    """Generate a 160-bit CSPRNG Base32 secret (no padding)."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def build_otpauth_uri(*, secret: str, account_email: str, issuer: str) -> str:
    label = quote(f"{issuer}:{account_email}")
    return (
        f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}"
        f"&algorithm=SHA1&digits={TOTP_DIGITS}&period={TOTP_PERIOD_SECONDS}"
    )


def compute_totp_code(secret_base32: str, *, time_step: int) -> str:
    padded = secret_base32.upper() + "=" * ((8 - len(secret_base32) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    counter = struct.pack(">Q", time_step)
    digest = hmac.new(key, counter, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % (
        10**TOTP_DIGITS
    )
    return str(code_int).zfill(TOTP_DIGITS)


def current_time_step(timestamp: float | None = None) -> int:
    return int((timestamp if timestamp is not None else time.time()) // TOTP_PERIOD_SECONDS)


def verify_totp_code(
    secret_base32: str,
    candidate_code: str,
    *,
    last_used_step: int | None = None,
    window: int = 1,
    now_timestamp: float | None = None,
) -> int | None:
    """Verify a 6-digit TOTP code with replay prevention.

    Returns the matched time_step if valid and strictly newer than last_used_step,
    otherwise returns None.
    """
    cleaned = candidate_code.strip().replace(" ", "")
    if len(cleaned) != TOTP_DIGITS or not cleaned.isdigit():
        return None

    step_now = current_time_step(now_timestamp)
    for delta in range(-window, window + 1):
        step = step_now + delta
        if last_used_step is not None and step <= last_used_step:
            continue
        expected = compute_totp_code(secret_base32, time_step=step)
        if hmac.compare_digest(expected, cleaned):
            return step
    return None


def generate_recovery_codes(count: int = 8) -> list[str]:
    """Generate human-readable single-use recovery codes (store hashed only)."""
    return [f"{secrets.token_hex(3)}-{secrets.token_hex(3)}".upper() for _ in range(count)]


def _derive_keys() -> tuple[bytes, bytes]:
    master = get_settings().jwt_secret_key.encode("utf-8")
    enc_key = hashlib.sha256(b"mfa-enc-v1:" + master).digest()
    mac_key = hashlib.sha256(b"mfa-mac-v1:" + master).digest()
    return enc_key, mac_key


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    block = 0
    while len(out) < length:
        out.extend(
            hmac.new(enc_key, nonce + struct.pack(">I", block), hashlib.sha256).digest()
        )
        block += 1
    return bytes(out[:length])


def encrypt_mfa_secret(plaintext_secret: str) -> str:
    """Encrypt a TOTP Base32 secret with nonce + keystream XOR + HMAC-SHA256 tag."""
    enc_key, mac_key = _derive_keys()
    nonce = secrets.token_bytes(16)
    pt = plaintext_secret.encode("utf-8")
    ks = _keystream(enc_key, nonce, len(pt))
    ct = bytes(a ^ b for a, b in zip(pt, ks, strict=True))
    tag = hmac.new(mac_key, b"v1:" + nonce + ct, hashlib.sha256).digest()
    return "v1:" + base64.urlsafe_b64encode(nonce + tag + ct).decode("ascii")


def decrypt_mfa_secret(ciphertext: str) -> str:
    """Decrypt and authenticate a stored TOTP secret ciphertext."""
    if not ciphertext.startswith("v1:"):
        raise ValueError("Unsupported MFA secret ciphertext format.")
    raw = base64.urlsafe_b64decode(ciphertext[3:].encode("ascii"))
    nonce, tag, ct = raw[:16], raw[16:48], raw[48:]
    enc_key, mac_key = _derive_keys()
    expected_tag = hmac.new(mac_key, b"v1:" + nonce + ct, hashlib.sha256).digest()
    if not hmac.compare_digest(expected_tag, tag):
        raise ValueError("MFA secret authentication tag verification failed.")
    ks = _keystream(enc_key, nonce, len(ct))
    return bytes(a ^ b for a, b in zip(ct, ks, strict=True)).decode("utf-8")
