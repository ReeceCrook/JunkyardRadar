from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.geo import make_point
from app.main import create_app
from app.models.user import User
from app.services.ingestion import ingest_yard
from tests.conftest import YardFactory

NOW = datetime(2026, 12, 3, 12, tzinfo=UTC)


@pytest.fixture
def located_user(db: Session, user: User) -> User:
    """User at ZIP 80921 (N. Colorado Springs) with a 60-mile radius."""
    user.home_zip = "80921"
    user.home_location = make_point(39.060887, -104.819136)
    user.search_radius_m = round(60 * 1609.344)
    db.flush()
    return user


@pytest.fixture
def three_yards(make_yard: YardFactory) -> dict[str, int]:
    return {
        "castle_rock": make_yard(39.3722, -104.8561, name="Castle Rock").id,  # ~22 mi
        "fountain": make_yard(38.6822, -104.7008, name="Fountain").id,  # ~27 mi
        "limon": make_yard(39.2639, -103.6922, name="Limon").id,  # ~62 mi
    }


@pytest.mark.usefixtures("located_user", "three_yards")
def test_yards_within_radius_nearest_first(api: TestClient, auth_headers: dict[str, str]) -> None:
    resp = api.get("/api/v1/yards", headers=auth_headers)
    assert resp.status_code == 200
    names = [y["name"] for y in resp.json()]
    assert names == ["Castle Rock", "Fountain"]  # Limon is outside 60 mi
    castle = resp.json()[0]
    assert 20 < castle["distance_miles"] < 24


@pytest.mark.usefixtures("located_user", "three_yards")
def test_radius_query_param_overrides_users_radius(
    api: TestClient, auth_headers: dict[str, str]
) -> None:
    names = [
        y["name"] for y in api.get("/api/v1/yards?radius_miles=100", headers=auth_headers).json()
    ]
    assert names == ["Castle Rock", "Fountain", "Limon"]


@pytest.mark.usefixtures("located_user")
def test_inactive_yards_are_hidden(
    api: TestClient, auth_headers: dict[str, str], make_yard: YardFactory
) -> None:
    make_yard(39.3722, -104.8561, name="Closed", is_active=False)
    assert api.get("/api/v1/yards", headers=auth_headers).json() == []


def test_listing_yards_requires_a_home_location(
    api: TestClient, auth_headers: dict[str, str]
) -> None:
    resp = api.get("/api/v1/yards", headers=auth_headers)
    assert resp.status_code == 409


def test_yards_require_auth(api: TestClient) -> None:
    assert api.get("/api/v1/yards").status_code == 401


@pytest.mark.usefixtures("located_user")
def test_yard_detail_with_distance_and_counts(
    api: TestClient, auth_headers: dict[str, str], db: Session, make_yard: YardFactory
) -> None:
    yard = make_yard(39.3722, -104.8561, name="Castle Rock")
    ingest_yard(db, yard.id, now=NOW)

    body = api.get(f"/api/v1/yards/{yard.slug}", headers=auth_headers).json()
    assert body["name"] == "Castle Rock"
    assert body["active_vehicle_count"] > 200
    assert 20 < body["distance_miles"] < 24
    assert body["address"] and body["postal_code"] == "80915"


@pytest.mark.usefixtures("located_user")
def test_inactive_yard_is_not_served(
    api: TestClient, auth_headers: dict[str, str], db: Session, make_yard: YardFactory
) -> None:
    """Review finding: deactivated yards were still served with stale "active" cars."""
    yard = make_yard()
    ingest_yard(db, yard.id, now=NOW)
    yard.is_active = False
    db.commit()
    assert api.get(f"/api/v1/yards/{yard.slug}", headers=auth_headers).status_code == 404
    assert api.get(f"/api/v1/yards/{yard.slug}/vehicles", headers=auth_headers).status_code == 404


def test_unknown_yard_is_404(api: TestClient, auth_headers: dict[str, str]) -> None:
    assert api.get("/api/v1/yards/nope", headers=auth_headers).status_code == 404
    assert api.get("/api/v1/yards/nope/vehicles", headers=auth_headers).status_code == 404


def test_vehicle_listing_pagination_filters_and_removed(
    api: TestClient, auth_headers: dict[str, str], db: Session, make_yard: YardFactory
) -> None:
    yard = make_yard()
    ingest_yard(db, yard.id, now=NOW)
    ingest_yard(db, yard.id, now=NOW + timedelta(days=5))
    url = f"/api/v1/yards/{yard.slug}/vehicles"

    def page(**params: int | bool) -> dict[str, Any]:
        resp = api.get(url, headers=auth_headers, params=params)
        # Include the body in the failure message: this test once failed without saying why.
        assert resp.status_code == 200, f"{resp.status_code}: {resp.text}"
        body: dict[str, Any] = resp.json()
        return body

    page1 = page(limit=20)
    page2 = page(limit=20, offset=20)
    assert len(page1["items"]) == len(page2["items"]) == 20
    assert {v["id"] for v in page1["items"]}.isdisjoint(v["id"] for v in page2["items"])
    assert all(v["removed_at"] is None for v in page1["items"])
    # Newest arrivals first.
    seen = [v["first_seen_at"] for v in page1["items"]]
    assert seen == sorted(seen, reverse=True)

    assert page(include_removed=True)["total"] > page1["total"]

    classics = page(year_max=1979, limit=200)
    assert classics["items"] and all(v["year"] <= 1979 for v in classics["items"])

    first = page1["items"][0]
    assert first["raw_make"] and first["row"] and first["stall"]


def test_admin_ingest_route_only_exists_in_dev(
    api: TestClient, auth_headers: dict[str, str], make_yard: YardFactory
) -> None:
    yard = make_yard()
    # The test app runs with ENV=test, so the dev route isn't mounted.
    assert (
        api.post(f"/api/v1/admin/yards/{yard.slug}/ingest", headers=auth_headers).status_code == 404
    )


def test_admin_ingest_route_in_dev(
    monkeypatch: pytest.MonkeyPatch,
    db: Session,
    auth_headers: dict[str, str],
    make_yard: YardFactory,
) -> None:
    from app.db.session import get_db

    monkeypatch.setenv("ENV", "dev")
    get_settings.cache_clear()
    try:
        app = create_app()
    finally:
        monkeypatch.setenv("ENV", "test")
        get_settings.cache_clear()
    app.dependency_overrides[get_db] = lambda: db
    yard = make_yard()
    with TestClient(app) as client:
        resp = client.post(f"/api/v1/admin/yards/{yard.slug}/ingest", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "succeeded" and resp.json()["new"] > 0
