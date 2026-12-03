from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.api.deps import DbSession
from app.core.config import get_settings
from app.core.security import create_access_token
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from app.services import auth as auth_service
from app.services.auth import IssuedRefreshToken

router = APIRouter(prefix="/auth", tags=["auth"])

# The cookie is only sent to /api/v1/auth/*, never to ordinary API calls. Combined with
# httpOnly (JS can't read it) and SameSite=Lax (not sent on cross-site POSTs, which blocks
# CSRF against /refresh), it's a narrow, hard-to-steal credential.
COOKIE_PATH = "/api/v1/auth"
REFRESH_COOKIE = "jr_refresh"

RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE)]


def _set_refresh_cookie(response: Response, issued: IssuedRefreshToken) -> None:
    settings = get_settings()
    response.set_cookie(
        key=REFRESH_COOKIE,
        value=issued.token,
        max_age=int((issued.expires_at - datetime.now(UTC)).total_seconds()),
        path=COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path=COOKIE_PATH, httponly=True, samesite="lax")


def _token_response(user: User) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(user.id),
        expires_in=get_settings().access_token_ttl_minutes * 60,
    )


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, db: DbSession, response: Response) -> TokenResponse:
    try:
        user = auth_service.register_user(
            db, email=body.email, password=body.password, display_name=body.display_name
        )
    except auth_service.EmailAlreadyRegisteredError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email is already registered") from None
    _set_refresh_cookie(response, auth_service.issue_refresh_token(db, user))
    return _token_response(user)


@router.post("/login")
def login(body: LoginRequest, db: DbSession, response: Response) -> TokenResponse:
    try:
        user = auth_service.authenticate(db, email=body.email, password=body.password)
    except auth_service.InvalidCredentialsError:
        # Same message for "no such email" and "wrong password": don't reveal which.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password") from None
    _set_refresh_cookie(response, auth_service.issue_refresh_token(db, user))
    return _token_response(user)


class ErrorResponse(BaseModel):
    detail: str


@router.post(
    "/refresh",
    response_model=TokenResponse,
    responses={401: {"model": ErrorResponse}},
)
def refresh(
    db: DbSession, response: Response, token: RefreshCookie = None
) -> Response | TokenResponse:
    """Exchange the refresh cookie for a new access token (and a rotated cookie)."""
    if token is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "No refresh token")
    try:
        user, issued = auth_service.rotate_refresh_token(db, token)
    except auth_service.InvalidRefreshTokenError:
        # Return (not raise) so the cookie deletion is sent: a raised HTTPException
        # discards headers set on the injected `response`.
        failed = JSONResponse({"detail": "Session expired"}, status.HTTP_401_UNAUTHORIZED)
        _clear_refresh_cookie(failed)
        return failed
    _set_refresh_cookie(response, issued)
    return _token_response(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(db: DbSession, response: Response, token: RefreshCookie = None) -> None:
    if token is not None:
        auth_service.revoke_refresh_token(db, token)
    _clear_refresh_cookie(response)
