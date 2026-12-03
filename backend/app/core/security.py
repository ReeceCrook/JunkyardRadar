"""Password hashing and token primitives. No database access here.

Two kinds of token:
- **Access token**: a short-lived signed JWT sent as `Authorization: Bearer`. Stateless:
  the API verifies the signature and expiry without a DB lookup.
- **Refresh token**: a long random opaque string in an httpOnly cookie. Only its SHA-256
  hash is stored, so a database leak doesn't hand out live sessions. (A fast hash is fine
  here, unlike for passwords: 256 bits of randomness can't be brute-forced.)
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Any

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings

_password_hash = PasswordHash.recommended()  # argon2id with library-recommended parameters


class InvalidTokenError(Exception):
    pass


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return _password_hash.verify(password, password_hash)


@lru_cache
def _dummy_hash() -> str:
    return _password_hash.hash("timing-equalizer")


def burn_password_check(password: str) -> None:
    """Spend the same time as a real check when the email doesn't exist.

    Without this, "unknown email" returns faster than "wrong password", which lets an
    attacker enumerate registered emails by timing the login endpoint.
    """
    _password_hash.verify(password, _dummy_hash())


def create_access_token(user_id: int, now: datetime | None = None) -> str:
    settings = get_settings()
    issued = now or datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "type": "access",
        "iat": issued,
        "exp": issued + timedelta(minutes=settings.access_token_ttl_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> int:
    """Return the user id, or raise InvalidTokenError (bad signature, expired, wrong type)."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            # Pin the algorithm list: never let the token's header choose (the "alg=none" attack).
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "iat", "type"]},
        )
    except jwt.PyJWTError as exc:
        raise InvalidTokenError(str(exc)) from exc
    if payload.get("type") != "access":
        raise InvalidTokenError("not an access token")
    try:
        return int(payload["sub"])
    except (TypeError, ValueError) as exc:
        raise InvalidTokenError("bad subject") from exc


def new_refresh_token() -> str:
    return secrets.token_urlsafe(32)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
