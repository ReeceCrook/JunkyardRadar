"""Wanted list API: CRUD, ownership, catalog validation and coverage previews."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models.catalog import BodyStyle, Make, Model, Platform
from app.models.wanted import WantedPartCriterion
from tests.conftest import UserFactory

URL = "/api/v1/wanted-parts"


class Ids:
    """Look up catalog IDs by name, the way a client would pick them from the pickers."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def platform(self, code: str) -> int:
        pid = self.db.scalar(select(Platform.id).where(Platform.code == code))
        assert pid is not None
        return pid

    def make(self, name: str) -> int:
        mid = self.db.scalar(select(Make.id).where(Make.name == name))
        assert mid is not None
        return mid

    def model(self, make: str, name: str) -> int:
        mid = self.db.scalar(
            select(Model.id).join(Make).where(Make.name == make, Model.name == name)
        )
        assert mid is not None
        return mid

    def body(self, code: str) -> int:
        bid = self.db.scalar(select(BodyStyle.id).where(BodyStyle.code == code))
        assert bid is not None
        return bid


@pytest.fixture
def ids(db: Session) -> Ids:
    return Ids(db)


def a_body_rear_end(ids: Ids) -> dict[str, Any]:
    """The spec's own example."""
    return {
        "name": "12-bolt rear end",
        "notes": "3.73 or 4.10 gears preferred",
        "criteria": [{"platform_id": ids.platform("GM-A"), "year_start": 1968, "year_end": 1972}],
    }


def test_create_platform_criterion_with_coverage_preview(
    api: TestClient, auth_headers: dict[str, str], ids: Ids
) -> None:
    resp = api.post(URL, headers=auth_headers, json=a_body_rear_end(ids))
    assert resp.status_code == 201
    part = resp.json()
    assert part["name"] == "12-bolt rear end" and part["is_active"] is True
    (crit,) = part["criteria"]
    assert crit["platform"]["code"] == "GM-A"
    assert crit["make"] is None
    assert crit["summary"] == "GM A-body (RWD), 1968–1972"

    covered = {
        f"{c['make']} {c['model']}": (c["year_start"], c["year_end"]) for c in crit["covers"]
    }
    assert covered["Chevrolet Chevelle"] == (1968, 1972)
    assert covered["Pontiac GTO"] == (1968, 1972)
    assert covered["Chevrolet Monte Carlo"] == (1970, 1972)  # clipped to when it was built
    assert "Chevrolet Camaro" not in covered


def test_create_make_model_criterion_with_body_style(
    api: TestClient, auth_headers: dict[str, str], ids: Ids
) -> None:
    body = {
        "name": "Quarter panel",
        "criteria": [
            {
                "make_id": ids.make("Chevrolet"),
                "model_id": ids.model("Chevrolet", "Chevelle"),
                "year_start": 1970,
                "year_end": 1970,
                "body_style_id": ids.body("2DR-HT"),
            }
        ],
    }
    crit = api.post(URL, headers=auth_headers, json=body).json()["criteria"][0]
    assert crit["summary"] == "Chevrolet Chevelle, 1970, 2-door hardtop"
    assert [c["model"] for c in crit["covers"]] == ["Chevelle"]


def test_make_only_criterion_is_allowed_and_covers_all_models_in_range(
    api: TestClient, auth_headers: dict[str, str], ids: Ids
) -> None:
    body = {
        "name": "Mopar valve covers",
        "criteria": [{"make_id": ids.make("Plymouth"), "year_start": 1970, "year_end": 1972}],
    }
    crit = api.post(URL, headers=auth_headers, json=body).json()["criteria"][0]
    assert crit["summary"] == "Any Plymouth, 1970–1972"
    assert {"Road Runner", "Duster", "Barracuda"} <= {c["model"] for c in crit["covers"]}


def test_multiple_criteria_and_listing_newest_first(
    api: TestClient, auth_headers: dict[str, str], ids: Ids
) -> None:
    first = api.post(URL, headers=auth_headers, json=a_body_rear_end(ids)).json()
    body = {
        "name": "Fox body 5-lug swap",
        "criteria": [
            {"platform_id": ids.platform("FORD-FOX"), "year_start": 1979, "year_end": 1993},
            {"platform_id": ids.platform("FORD-SN95"), "year_start": 1994, "year_end": 2004},
        ],
    }
    second = api.post(URL, headers=auth_headers, json=body).json()
    assert len(second["criteria"]) == 2

    listing = api.get(URL, headers=auth_headers).json()
    assert [p["id"] for p in listing] == [second["id"], first["id"]]


@pytest.mark.parametrize(
    ("criterion", "message"),
    [
        # Shape (rejected by the schema)
        ({"year_start": 1970, "year_end": 1972}, "platform or a make"),
        (
            {"platform_id": 1, "make_id": 1, "year_start": 1970, "year_end": 1972},
            "platform or a make",
        ),
        ({"year_start": 1972, "year_end": 1970, "make_id": 1}, "year_start"),
    ],
)
def test_criterion_shape_is_validated(
    api: TestClient, auth_headers: dict[str, str], criterion: dict[str, int], message: str
) -> None:
    resp = api.post(URL, headers=auth_headers, json={"name": "x", "criteria": [criterion]})
    assert resp.status_code == 422
    assert message in str(resp.json()["detail"])


def test_model_outside_its_build_years_is_rejected_with_a_helpful_message(
    api: TestClient, auth_headers: dict[str, str], ids: Ids
) -> None:
    body = {
        "name": "Camaro hood",
        "criteria": [
            {
                "make_id": ids.make("Chevrolet"),
                "model_id": ids.model("Chevrolet", "Camaro"),
                "year_start": 1960,
                "year_end": 1965,
            }
        ],
    }
    resp = api.post(URL, headers=auth_headers, json=body)
    assert resp.status_code == 422
    assert resp.json()["detail"] == (
        "Vehicle 1: the Chevrolet Camaro wasn't built in 1960–1965 (built 1967–2002, 2010–2024)"
    )


def test_platform_outside_its_years_is_rejected(
    api: TestClient, auth_headers: dict[str, str], ids: Ids
) -> None:
    body = {
        "name": "x",
        "criteria": [
            {"platform_id": ids.platform("MOPAR-E"), "year_start": 1980, "year_end": 1985}
        ],
    }
    resp = api.post(URL, headers=auth_headers, json=body)
    assert resp.status_code == 422
    assert resp.json()["detail"] == (
        "Vehicle 1: nothing was built on the Chrysler E-body in 1980–1985 (used 1970–1974)"
    )


def test_model_must_belong_to_make(api: TestClient, auth_headers: dict[str, str], ids: Ids) -> None:
    body = {
        "name": "x",
        "criteria": [
            {
                "make_id": ids.make("Ford"),
                "model_id": ids.model("Chevrolet", "Chevelle"),
                "year_start": 1970,
                "year_end": 1970,
            }
        ],
    }
    resp = api.post(URL, headers=auth_headers, json=body)
    assert resp.status_code == 422 and "isn't a Ford" in resp.json()["detail"]


def test_unknown_ids_and_future_years_are_rejected(
    api: TestClient, auth_headers: dict[str, str], ids: Ids
) -> None:
    for criterion in (
        {"make_id": 999_999, "year_start": 1970, "year_end": 1970},
        {"platform_id": 999_999, "year_start": 1970, "year_end": 1970},
        {
            "make_id": ids.make("Ford"),
            "year_start": 1970,
            "year_end": 1970,
            "body_style_id": 999_999,
        },
        {"make_id": ids.make("Ford"), "year_start": 2099, "year_end": 2099},
    ):
        resp = api.post(URL, headers=auth_headers, json={"name": "x", "criteria": [criterion]})
        assert resp.status_code == 422, criterion


def test_name_and_criteria_count_are_validated(
    api: TestClient, auth_headers: dict[str, str], ids: Ids
) -> None:
    one = {"make_id": ids.make("Ford"), "year_start": 1970, "year_end": 1970}
    assert (
        api.post(URL, headers=auth_headers, json={"name": "   ", "criteria": [one]}).status_code
        == 422
    )
    assert (
        api.post(URL, headers=auth_headers, json={"name": "x", "criteria": []}).status_code == 422
    )
    too_many = {"name": "x", "criteria": [one] * 11}
    assert api.post(URL, headers=auth_headers, json=too_many).status_code == 422


def test_patch_updates_fields_and_replaces_criteria(
    api: TestClient, auth_headers: dict[str, str], ids: Ids, db: Session
) -> None:
    part = api.post(URL, headers=auth_headers, json=a_body_rear_end(ids)).json()
    old_criterion_id = part["criteria"][0]["id"]

    resp = api.patch(f"{URL}/{part['id']}", headers=auth_headers, json={"is_active": False})
    assert resp.json()["is_active"] is False
    assert resp.json()["notes"] == "3.73 or 4.10 gears preferred"  # untouched
    assert resp.json()["criteria"][0]["id"] == old_criterion_id  # untouched

    new_criteria = [{"platform_id": ids.platform("GM-G"), "year_start": 1978, "year_end": 1988}]
    resp = api.patch(
        f"{URL}/{part['id']}", headers=auth_headers, json={"criteria": new_criteria, "notes": None}
    )
    body = resp.json()
    assert body["notes"] is None
    assert [c["platform"]["code"] for c in body["criteria"]] == ["GM-G"]
    assert db.get(WantedPartCriterion, old_criterion_id) is None  # old row deleted


def test_invalid_patch_changes_nothing(
    api: TestClient, auth_headers: dict[str, str], ids: Ids
) -> None:
    part = api.post(URL, headers=auth_headers, json=a_body_rear_end(ids)).json()
    bad = [{"platform_id": ids.platform("MOPAR-E"), "year_start": 1990, "year_end": 1991}]
    resp = api.patch(
        f"{URL}/{part['id']}", headers=auth_headers, json={"name": "y", "criteria": bad}
    )
    assert resp.status_code == 422
    after = api.get(f"{URL}/{part['id']}", headers=auth_headers).json()
    assert after["name"] == "12-bolt rear end"
    assert after["criteria"][0]["platform"]["code"] == "GM-A"


def test_delete(api: TestClient, auth_headers: dict[str, str], ids: Ids) -> None:
    part = api.post(URL, headers=auth_headers, json=a_body_rear_end(ids)).json()
    assert api.delete(f"{URL}/{part['id']}", headers=auth_headers).status_code == 204
    assert api.get(f"{URL}/{part['id']}", headers=auth_headers).status_code == 404
    assert api.get(URL, headers=auth_headers).json() == []


def test_users_cannot_see_or_touch_each_others_parts(
    api: TestClient, auth_headers: dict[str, str], ids: Ids, make_user: UserFactory
) -> None:
    mine = api.post(URL, headers=auth_headers, json=a_body_rear_end(ids)).json()
    other = {"Authorization": f"Bearer {create_access_token(make_user().id)}"}

    assert api.get(URL, headers=other).json() == []
    assert api.get(f"{URL}/{mine['id']}", headers=other).status_code == 404
    assert (
        api.patch(f"{URL}/{mine['id']}", headers=other, json={"name": "mine now"}).status_code
        == 404
    )
    assert api.delete(f"{URL}/{mine['id']}", headers=other).status_code == 404
    assert api.get(f"{URL}/{mine['id']}", headers=auth_headers).json()["name"] == "12-bolt rear end"


def test_wanted_parts_require_auth(api: TestClient) -> None:
    assert api.get(URL).status_code == 401


# --- catalog endpoints --------------------------------------------------------------


def test_catalog_pickers(api: TestClient, auth_headers: dict[str, str], ids: Ids) -> None:
    makes = api.get("/api/v1/catalog/makes", headers=auth_headers).json()
    names = [m["name"] for m in makes]
    assert names == sorted(names) and "Chevrolet" in names

    models = api.get(
        f"/api/v1/catalog/makes/{ids.make('Chevrolet')}/models", headers=auth_headers
    ).json()
    chevelle = next(m for m in models if m["name"] == "Chevelle")
    assert (chevelle["year_start"], chevelle["year_end"]) == (1964, 1977)
    assert chevelle["platform_codes"] == ["GM-A"]
    silverado = next(m for m in models if m["name"] == "Silverado 1500")
    assert silverado["year_end"] is None  # still in production

    platforms = api.get("/api/v1/catalog/platforms", headers=auth_headers).json()
    a_body = next(p for p in platforms if p["code"] == "GM-A")
    assert (a_body["year_start"], a_body["year_end"]) == (1964, 1977)
    assert any(m["model"] == "GTO" for m in a_body["members"])

    bodies = api.get("/api/v1/catalog/body-styles", headers=auth_headers).json()
    assert any(b["code"] == "2DR-HT" for b in bodies)
    assert api.get("/api/v1/catalog/engines", headers=auth_headers).status_code == 200
    assert api.get("/api/v1/catalog/makes/999999/models", headers=auth_headers).status_code == 404
