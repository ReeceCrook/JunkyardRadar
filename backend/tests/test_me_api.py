import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.user import User
from scripts.load_zip_codes import DATA, load_zip_codes

ME = "/api/v1/me"
LOCATION = "/api/v1/me/location"


@pytest.mark.usefixtures("zips")
def test_set_location_by_zip(api: TestClient, auth_headers: dict[str, str]) -> None:
    resp = api.put(LOCATION, headers=auth_headers, json={"zip": "80921", "radius_miles": 75})
    assert resp.status_code == 200
    me = resp.json()
    assert me["home_zip"] == "80921"
    assert me["home_lat"] == pytest.approx(39.0609, abs=1e-3)
    assert me["home_lng"] == pytest.approx(-104.8191, abs=1e-3)
    assert me["search_radius_miles"] == 75.0
    assert me["has_location"] is True


@pytest.mark.usefixtures("zips")
def test_location_is_stored_as_queryable_geography(
    api: TestClient, db: Session, user: User, auth_headers: dict[str, str]
) -> None:
    """The point must be usable by PostGIS distance math (what matching relies on in M5)."""
    from sqlalchemy import func, select

    from app.models.zip_code import ZipCode

    api.put(LOCATION, headers=auth_headers, json={"zip": "80921", "radius_miles": 50})
    denver = select(ZipCode.location).where(ZipCode.zip == "80202").scalar_subquery()
    meters = db.scalar(
        select(func.ST_Distance(User.home_location, denver)).where(User.id == user.id)
    )
    assert meters is not None
    # N. Colorado Springs to downtown Denver is ~49 miles in a straight line.
    assert 45 < meters / 1609.344 < 52


@pytest.mark.usefixtures("zips")
def test_unknown_zip_is_422(api: TestClient, auth_headers: dict[str, str]) -> None:
    resp = api.put(LOCATION, headers=auth_headers, json={"zip": "00000", "radius_miles": 50})
    assert resp.status_code == 422
    assert "00000" in resp.json()["detail"]


@pytest.mark.usefixtures("zips")
def test_set_location_by_coordinates_clears_zip(
    api: TestClient, auth_headers: dict[str, str]
) -> None:
    api.put(LOCATION, headers=auth_headers, json={"zip": "80921", "radius_miles": 50})
    resp = api.put(
        LOCATION, headers=auth_headers, json={"lat": 38.9, "lng": -104.7, "radius_miles": 25}
    )
    me = resp.json()
    assert me["home_zip"] is None
    assert (me["home_lat"], me["home_lng"]) == pytest.approx((38.9, -104.7))


@pytest.mark.parametrize(
    "body",
    [
        {"radius_miles": 50},  # neither
        {"zip": "80921", "lat": 1, "lng": 1, "radius_miles": 50},  # both
        {"lat": 38.9, "radius_miles": 50},  # lat without lng
        {"zip": "8092", "radius_miles": 50},  # malformed zip
        {"zip": "80921", "radius_miles": 0},
        {"zip": "80921", "radius_miles": 0.0001},  # review finding: rounded to 0 m → 500
        {"zip": "80921", "radius_miles": 501},
        {"lat": 91, "lng": 0, "radius_miles": 50},
    ],
)
def test_invalid_location_payloads(
    api: TestClient, auth_headers: dict[str, str], body: dict[str, object]
) -> None:
    assert api.put(LOCATION, headers=auth_headers, json=body).status_code == 422


def test_location_requires_auth(api: TestClient) -> None:
    assert api.put(LOCATION, json={"zip": "80921", "radius_miles": 5}).status_code == 401


def test_patch_me_updates_only_sent_fields(api: TestClient, auth_headers: dict[str, str]) -> None:
    resp = api.patch(ME, headers=auth_headers, json={"display_name": "Chevelle Guy"})
    assert resp.json()["display_name"] == "Chevelle Guy"
    assert resp.json()["email_alerts_enabled"] is True

    resp = api.patch(ME, headers=auth_headers, json={"email_alerts_enabled": False})
    assert resp.json()["display_name"] == "Chevelle Guy"  # untouched
    assert resp.json()["email_alerts_enabled"] is False

    resp = api.patch(ME, headers=auth_headers, json={"display_name": None})
    assert resp.json()["display_name"] is None  # explicit null clears


def test_zip_loader_is_idempotent(db: Session) -> None:
    conn = db.connection()
    first = load_zip_codes(conn, DATA)
    second = load_zip_codes(conn, DATA)
    assert first == second > 30_000
