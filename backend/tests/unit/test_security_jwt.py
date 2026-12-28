"""Unit tests for JWT issuance and strict validation."""

from __future__ import annotations

import uuid

import pytest

from app.core.exceptions import AuthenticationError
from app.security.jwt import (
    create_access_token,
    create_refresh_token,
    decode_and_verify_token,
)


def test_access_token_roundtrip() -> None:
    uid = uuid.uuid4()
    token, expires_in = create_access_token(user_id=uid, roles=["investigator"])
    assert expires_in > 0

    payload = decode_and_verify_token(token, expected_type="access")
    assert payload.subject == str(uid)
    assert payload.token_type == "access"
    assert payload.roles == ("investigator",)


def test_wrong_token_type_is_rejected() -> None:
    uid = uuid.uuid4()
    refresh, _, _ = create_refresh_token(user_id=uid)
    with pytest.raises(AuthenticationError, match="Expected access token"):
        decode_and_verify_token(refresh, expected_type="access")


def test_tampered_token_is_rejected() -> None:
    uid = uuid.uuid4()
    token, _ = create_access_token(user_id=uid, roles=["viewer"])
    tampered = token[:-4] + ("AAAA" if not token.endswith("AAAA") else "BBBB")
    with pytest.raises(AuthenticationError):
        decode_and_verify_token(tampered, expected_type="access")
