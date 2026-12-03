"""Shared FastAPI dependencies."""

import logging
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import InvalidTokenError, decode_access_token
from app.db.session import get_db
from app.models.user import User

logger = logging.getLogger(__name__)

DbSession = Annotated[Session, Depends(get_db)]

# auto_error=False so we return our own 401 (with WWW-Authenticate) instead of a 403.
_bearer = HTTPBearer(auto_error=False)

_UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Not authenticated",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_current_user(
    db: DbSession,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> User:
    if creds is None:
        raise _UNAUTHORIZED
    try:
        user_id = decode_access_token(creds.credentials)
    except InvalidTokenError as exc:
        # Log why (never the token itself) so auth failures are debuggable.
        logger.info("rejected access token: %s", exc)
        raise _UNAUTHORIZED from None
    user = db.get(User, user_id)
    if user is None:  # deleted after the token was issued
        logger.info("access token for missing user %s", user_id)
        raise _UNAUTHORIZED
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
