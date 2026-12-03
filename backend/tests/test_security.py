"""Unit tests for password and token primitives (no database)."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import get_settings
from app.core.security import (
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)


def test_password_hash_roundtrip() -> None:
    h = hash_password("a long enough password")
    assert h.startswith("$argon2id$")
    assert verify_password("a long enough password", h)
    assert not verify_password("wrong password!!", h)


def test_password_hashes_are_salted() -> None:
    assert hash_password("same password 123") != hash_password("same password 123")


def test_access_token_roundtrip() -> None:
    assert decode_access_token(create_access_token(42)) == 42


def test_expired_access_token_rejected() -> None:
    issued = datetime.now(UTC) - timedelta(minutes=get_settings().access_token_ttl_minutes + 1)
    with pytest.raises(InvalidTokenError):
        decode_access_token(create_access_token(42, now=issued))


def test_token_signed_with_other_key_rejected() -> None:
    now = datetime.now(UTC)
    forged = jwt.encode(
        {"sub": "42", "type": "access", "iat": now, "exp": now + timedelta(minutes=5)},
        "attacker-controlled-secret-that-is-long-enough",
        algorithm="HS256",
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(forged)


def test_unsigned_alg_none_token_rejected() -> None:
    now = datetime.now(UTC)
    unsigned = jwt.encode(
        {"sub": "42", "type": "access", "iat": now, "exp": now + timedelta(minutes=5)},
        key=None,
        algorithm="none",
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(unsigned)


def test_non_access_token_type_rejected() -> None:
    s = get_settings()
    now = datetime.now(UTC)
    other = jwt.encode(
        {"sub": "42", "type": "refresh", "iat": now, "exp": now + timedelta(minutes=5)},
        s.jwt_secret,
        algorithm=s.jwt_algorithm,
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(other)


def test_refresh_tokens_are_random_and_hash_deterministically() -> None:
    a, b = new_refresh_token(), new_refresh_token()
    assert a != b and len(a) >= 40
    assert hash_refresh_token(a) == hash_refresh_token(a)
    assert hash_refresh_token(a) != a


def test_prod_refuses_default_secret() -> None:
    from pydantic import ValidationError

    from app.core.config import Settings

    with pytest.raises(ValidationError):
        Settings(env="prod")
    Settings(env="prod", jwt_secret="x" * 40, cookie_secure=True)  # ok
