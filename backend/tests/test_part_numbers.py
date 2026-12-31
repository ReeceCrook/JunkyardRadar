"""Looking a number up: exact numbers only, and every car the part came from."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.interchange import InterchangePart
from app.models.user import User
from app.services import interchange
from app.services.catalog import CatalogIndex
from app.services.interchange_loader import load_library, read_library
from tests.conftest import Fits, UserFactory

URL = "/api/v1/interchange-parts/by-number"


@pytest.fixture
def look(api: TestClient, auth_headers: dict[str, str]) -> Any:
    def _look(number: str) -> list[dict[str, Any]]:
        resp = api.get(URL, headers=auth_headers, params={"number": number})
        assert resp.status_code == 200, resp.text
        found: list[dict[str, Any]] = resp.json()
        return found

    return _look


def add(db: Session, user: User, *fitments: Any, **fields: Any) -> InterchangePart:
    fields = {"name": "Knuckle", "part_number": None, "notes": None, **fields}
    return interchange.create_part(db, user, CatalogIndex.load(db), fitments=fitments, **fields)


def test_requires_sign_in(api: TestClient) -> None:
    assert api.get(URL, params={"number": "1234567"}).status_code == 401


@pytest.mark.parametrize("typed", ["C9OZ-4234-A", "c9oz 4234 a", " C9OZ4234A "])
def test_case_spaces_and_dashes_dont_matter(
    db: Session, user: User, fits: Fits, look: Any, typed: str
) -> None:
    add(db, user, fits("Dodge", "W100", 1972, 1974), part_number="C9OZ-4234-A")
    (match,) = look(typed)
    assert (match["matched_on"], match["matched_number"]) == ("part_number", "C9OZ-4234-A")


def test_a_near_miss_is_not_a_match(db: Session, user: User, fits: Fits, look: Any) -> None:
    add(db, user, fits("Dodge", "W100", 1972, 1974), part_number="3507883")
    for wrong in ("3507884", "350788", "35078830", "507883"):
        assert look(wrong) == []


def test_either_number_of_a_pair_is_found(db: Session, user: User, fits: Fits, look: Any) -> None:
    add(db, user, fits("Dodge", "W100", 1972, 1974), part_number="2071892 / 2071893")
    (match,) = look("2071893")
    assert (match["matched_number"], match["other_numbers"]) == ("2071893", ["2071892"])
    (both,) = look("2071892 / 2071893")
    assert both["other_numbers"] == []


def test_odd_letters_cant_break_a_lookup(db: Session, user: User, fits: Fits, look: Any) -> None:
    add(db, user, fits("Dodge", "W100", 1972, 1974), part_number="12\u00df34\u0131567\u017f")
    assert [m["matched_on"] for m in look("1234567")] == ["part_number"]


def test_a_casting_number_is_told_apart_and_comes_second(
    db: Session, user: User, fits: Fits, look: Any
) -> None:
    w100 = fits("Dodge", "W100", 1972, 1974)
    add(db, user, w100, name="A casting", part_number="1111111", casting_numbers="2222222, 3333333")
    add(db, user, w100, name="The part", part_number="2222222")
    assert [(m["part"]["name"], m["matched_on"]) for m in look("2222222")] == [
        ("The part", "part_number"),
        ("A casting", "casting_number"),
    ]


def test_neighbouring_years_are_joined_but_gaps_and_other_sources_arent(
    db: Session, user: User, fits: Fits, look: Any
) -> None:
    add(
        db, user,
        fits("Dodge", "Ramcharger", 1976, 1976, source="1976 book"),
        fits("Dodge", "Ramcharger", 1974, 1975, source="1975 book"),
        fits("Dodge", "Ramcharger", 1978, 1979),
        fits("Dodge", "Ramcharger", 1980, 1980, source_kind="secondhand"),
        part_number="3507883",
    )  # fmt: skip
    (match,) = look("3507883")
    assert [(v["summary"], v["confidence"]) for v in match["vehicles"]] == [
        ("Dodge Ramcharger, 1974–1976", "high"),
        ("Dodge Ramcharger, 1978–1979", "high"),
        ("Dodge Ramcharger, 1980", "low"),
    ]
    assert len(match["part"]["fitments"]) == 4  # each still with its own source


def test_other_peoples_parts_show_only_if_shared(
    db: Session, user: User, make_user: UserFactory, fits: Fits, look: Any
) -> None:
    stranger, w100 = make_user(), fits("Dodge", "W100", 1972, 1974)
    add(db, stranger, w100, part_number="3507883")
    assert look("3507883") == []
    add(db, stranger, w100, part_number="3507883", is_public=True)
    (match,) = look("3507883")
    assert match["vehicles"][0]["confidence"] == "low"


@pytest.mark.parametrize("number", ["", "12", "---", "AXLE", "1234567 / 12"])
def test_part_of_a_number_is_refused(
    api: TestClient, auth_headers: dict[str, str], number: str
) -> None:
    resp = api.get(URL, headers=auth_headers, params={"number": number})
    assert resp.status_code == 422 and "whole number" in resp.json()["detail"]


def test_every_number_in_the_shared_library_can_be_looked_up(db: Session, look: Any) -> None:
    load_library(db)
    parts = [p for p in read_library().parts if p.part_number]
    pair = next(p for p in parts if p.part_number and " / " in p.part_number)
    for part in (parts[0], pair, parts[-1]):
        assert part.part_number
        for number in part.part_number.split(" / "):
            assert part.name in [m["part"]["name"] for m in look(number)]


def test_a_new_casting_number_starts_again_without_votes(
    db: Session, user: User, make_user: UserFactory, fits: Fits
) -> None:
    w100 = fits("Dodge", "W100", 1972, 1974)
    part = add(db, user, w100, part_number="3507883", is_public=True)
    interchange.vote(db, make_user(), part.id, part.fitments[0].id, True)
    fields: dict[str, Any] = {
        "name": part.name, "part_number": "3507883", "notes": None, "is_public": True,
    }  # fmt: skip
    idx = CatalogIndex.load(db)
    same = interchange.replace_part(db, user, idx, part.id, fitments=[w100], **fields)
    assert same.fitments[0].confirm_count == 1
    changed = interchange.replace_part(
        db, user, idx, part.id, fitments=[w100], casting_numbers="7654321", **fields
    )
    assert changed.fitments[0].confirm_count == 0
