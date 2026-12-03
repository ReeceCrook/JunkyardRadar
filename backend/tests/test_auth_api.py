from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import REFRESH_COOKIE
from app.core.security import create_access_token, hash_refresh_token
from app.models.user import RefreshToken, User
from tests.conftest import DEFAULT_PASSWORD

REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
LOGOUT = "/api/v1/auth/logout"
ME = "/api/v1/me"


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# --- register ------------------------------------------------------------------------


def test_register_returns_token_and_sets_httponly_refresh_cookie(api: TestClient) -> None:
    resp = api.post(REGISTER, json={"email": "New@Example.com", "password": DEFAULT_PASSWORD})
    assert resp.status_code == 201
    body = resp.json()
    assert body["token_type"] == "bearer" and body["expires_in"] == 900

    set_cookie = resp.headers["set-cookie"]
    assert set_cookie.startswith(f"{REFRESH_COOKIE}=")
    assert "HttpOnly" in set_cookie
    assert "Path=/api/v1/auth" in set_cookie
    assert "SameSite=lax" in set_cookie

    me = api.get(ME, headers=_bearer(body["access_token"])).json()
    assert me["email"] == "new@example.com"  # normalized
    assert me["has_location"] is False
    assert me["search_radius_miles"] == 100.0


def test_register_duplicate_email_is_case_insensitive(api: TestClient, user: User) -> None:
    resp = api.post(REGISTER, json={"email": "RESTORER@example.com", "password": DEFAULT_PASSWORD})
    assert resp.status_code == 409


def test_register_rejects_short_password(api: TestClient) -> None:
    resp = api.post(REGISTER, json={"email": "a@example.com", "password": "short"})
    assert resp.status_code == 422


def test_register_rejects_invalid_email(api: TestClient) -> None:
    resp = api.post(REGISTER, json={"email": "not-an-email", "password": DEFAULT_PASSWORD})
    assert resp.status_code == 422


# --- login ---------------------------------------------------------------------------


def test_login_success(api: TestClient, user: User) -> None:
    resp = api.post(LOGIN, json={"email": user.email, "password": DEFAULT_PASSWORD})
    assert resp.status_code == 200
    assert api.get(ME, headers=_bearer(resp.json()["access_token"])).json()["id"] == user.id


def test_login_failures_do_not_reveal_which_part_was_wrong(api: TestClient, user: User) -> None:
    wrong_pw = api.post(LOGIN, json={"email": user.email, "password": "not the password"})
    no_user = api.post(LOGIN, json={"email": "nobody@example.com", "password": "whatever123"})
    assert wrong_pw.status_code == no_user.status_code == 401
    assert wrong_pw.json() == no_user.json()


# --- /me auth ------------------------------------------------------------------------


def test_me_requires_token(api: TestClient) -> None:
    resp = api.get(ME)
    assert resp.status_code == 401
    assert resp.headers["www-authenticate"] == "Bearer"


def test_me_rejects_garbage_and_expired_tokens(api: TestClient, user: User) -> None:
    assert api.get(ME, headers=_bearer("garbage")).status_code == 401
    old = create_access_token(user.id, now=datetime.now(UTC) - timedelta(hours=1))
    assert api.get(ME, headers=_bearer(old)).status_code == 401


def test_me_rejects_token_for_deleted_user(api: TestClient, db: Session, user: User) -> None:
    token = create_access_token(user.id)
    db.delete(user)
    db.flush()
    assert api.get(ME, headers=_bearer(token)).status_code == 401


# --- refresh rotation ------------------------------------------------------------------


def _login(api: TestClient, user: User) -> str:
    resp = api.post(LOGIN, json={"email": user.email, "password": DEFAULT_PASSWORD})
    cookie = resp.cookies.get(REFRESH_COOKIE)
    assert cookie
    return cookie


def test_refresh_rotates_the_cookie_and_issues_working_access_token(
    api: TestClient, user: User
) -> None:
    first = _login(api, user)
    resp = api.post(REFRESH)
    assert resp.status_code == 200
    second = resp.cookies.get(REFRESH_COOKIE)
    assert second and second != first
    assert api.get(ME, headers=_bearer(resp.json()["access_token"])).status_code == 200


def test_refresh_without_cookie_is_401(api: TestClient) -> None:
    assert api.post(REFRESH).status_code == 401


def test_reusing_a_rotated_refresh_token_revokes_every_session(
    api: TestClient, db: Session, user: User
) -> None:
    stolen = _login(api, user)
    api.post(REFRESH)  # legitimate client rotates; `stolen` is now revoked

    api.cookies.clear()
    api.cookies.set(REFRESH_COOKIE, stolen, path="/api/v1/auth")
    replay = api.post(REFRESH)
    assert replay.status_code == 401
    assert f"{REFRESH_COOKIE}=" in replay.headers["set-cookie"]  # cookie cleared
    assert "Max-Age=0" in replay.headers["set-cookie"]

    active = db.scalars(
        select(RefreshToken).where(
            RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)
        )
    ).all()
    assert active == []  # the legitimate client's new token was revoked too


def test_expired_refresh_token_is_rejected(api: TestClient, db: Session, user: User) -> None:
    token = _login(api, user)
    stored = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(token))
    )
    assert stored is not None
    stored.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.flush()
    assert api.post(REFRESH).status_code == 401


def test_logout_revokes_refresh_token(api: TestClient, user: User) -> None:
    token = _login(api, user)
    assert api.post(LOGOUT).status_code == 204
    api.cookies.clear()
    api.cookies.set(REFRESH_COOKIE, token, path="/api/v1/auth")
    assert api.post(REFRESH).status_code == 401
