"""Registration, login and refresh-token lifecycle.

Refresh tokens are *rotated*: every refresh revokes the presented token and issues a new
one. If a token that was already rotated is presented again, someone else has a copy
(it was stolen). We can't tell which party is legitimate, so we revoke every session
for that user and force a fresh login. This is standard "refresh token reuse detection".
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    burn_password_check,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)
from app.models.user import RefreshToken, User


class EmailAlreadyRegisteredError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


class InvalidRefreshTokenError(Exception):
    pass


@dataclass(frozen=True)
class IssuedRefreshToken:
    token: str  # the raw value; only ever sent to the client, never stored
    expires_at: datetime


def register_user(
    db: Session, *, email: str, password: str, display_name: str | None = None
) -> User:
    user = User(email=email, password_hash=hash_password(password), display_name=display_name)
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        # Rely on the unique index rather than SELECT-then-INSERT: two simultaneous
        # sign-ups with the same email can't both slip through a race.
        db.rollback()
        raise EmailAlreadyRegisteredError(email) from exc
    db.commit()
    return user


def authenticate(db: Session, *, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        burn_password_check(password)
        raise InvalidCredentialsError
    if not verify_password(password, user.password_hash):
        raise InvalidCredentialsError
    return user


def issue_refresh_token(db: Session, user: User, now: datetime | None = None) -> IssuedRefreshToken:
    now = now or datetime.now(UTC)
    raw = new_refresh_token()
    expires_at = now + timedelta(days=get_settings().refresh_token_ttl_days)
    db.add(RefreshToken(user_id=user.id, token_hash=hash_refresh_token(raw), expires_at=expires_at))
    db.commit()
    return IssuedRefreshToken(token=raw, expires_at=expires_at)


def rotate_refresh_token(
    db: Session, raw_token: str, now: datetime | None = None
) -> tuple[User, IssuedRefreshToken]:
    now = now or datetime.now(UTC)
    # FOR UPDATE: two concurrent refreshes with the same token serialize here, so only
    # one can rotate it; the other sees it revoked (and is treated as reuse).
    stored = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_refresh_token(raw_token))
        .with_for_update()
    )
    if stored is None:
        raise InvalidRefreshTokenError("unknown token")
    if stored.revoked_at is not None:
        revoke_all_for_user(db, stored.user_id, now)
        raise InvalidRefreshTokenError("token reuse detected; all sessions revoked")
    if stored.expires_at <= now:
        raise InvalidRefreshTokenError("token expired")

    stored.revoked_at = now
    user = stored.user
    return user, issue_refresh_token(db, user, now)  # commits both changes together


def revoke_refresh_token(db: Session, raw_token: str, now: datetime | None = None) -> None:
    db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.token_hash == hash_refresh_token(raw_token),
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now or datetime.now(UTC))
    )
    db.commit()


def revoke_all_for_user(db: Session, user_id: int, now: datetime | None = None) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now or datetime.now(UTC))
    )
    db.commit()
