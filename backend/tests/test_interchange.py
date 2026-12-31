"""Interchange: one part, every vehicle that carries it, and why a car was matched."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_access_token
from app.models.interchange import InterchangePart, PartFitment
from app.models.notification import Notification, NotificationMatch
from app.models.user import User
from app.models.wanted import WantedPart
from app.services import interchange
from app.services.alerts import send_pending
from app.services.catalog import CatalogIndex
from app.services.interchange import FitmentInput
from app.services.interchange_loader import (
    SAMPLE_PATH,
    LibrarySpec,
    load_library,
    load_samples,
    read_library,
)
from app.services.matching import match_pending
from app.services.users import set_location
from tests.conftest import Fits, UserFactory, YardFactory, model_ids
from tests.test_alerts import Outbox, text_of
from tests.test_matching import COS, World, car

API = "/api/v1/interchange-parts"
WANTED = "/api/v1/wanted-parts"


@pytest.fixture
def world(db: Session, make_yard: YardFactory) -> World:
    return World(db, make_yard())


@pytest.fixture
def owner(db: Session, user: User) -> User:
    return set_location(db, user, radius_miles=50, lat=COS[0], lng=COS[1])


def add(db: Session, user: User, *fitments: FitmentInput, name: str = "Axle") -> InterchangePart:
    return interchange.create_part(
        db, user, CatalogIndex.load(db),
        name=name, part_number=None, notes=None, fitments=fitments,
    )  # fmt: skip


def edit(db: Session, user: User, part: InterchangePart, *fitments: FitmentInput) -> None:
    interchange.replace_part(
        db, user, CatalogIndex.load(db), part.id,
        name=part.name, part_number=None, notes=None, fitments=fitments,
    )  # fmt: skip


def reasons(db: Session) -> dict[str, tuple[bool, str | None]]:
    """Stock number → (did the user list the car, the source that says it fits)."""
    rows = db.scalars(select(NotificationMatch).execution_options(populate_existing=True))
    return {
        m.notification.yard_vehicle.external_id: (m.listed, m.fitment.source if m.fitment else None)
        for m in rows
    }


# --- matching ----------------------------------------------------------------------------


def test_one_part_finds_every_vehicle_that_carries_it(
    db: Session, world: World, owner: User, fits: Fits
) -> None:
    part = add(
        db, owner,
        fits("Dodge", "W100", 1972, 1974, source="A"),
        fits("Dodge", "Ramcharger", 1974, 1975, source="B"),
    )  # fmt: skip
    world.link(owner, part.id)
    world.arrive(
        car("LISTED", 1973, "DODGE", "W-100"),
        car("OTHER", 1974, "DODGE", "RAMCHARGER"),
        car("TOO-NEW", 1976, "DODGE", "RAMCHARGER"),
        car("2WD", 1973, "DODGE", "D100"),
        car("UNKNOWN", 1973, "DODGE", "POWER THING"),
    )
    assert match_pending(db).notifications == 2
    assert reasons(db) == {"LISTED": (False, "A"), "OTHER": (False, "B")}


def test_a_listed_car_is_still_listed_when_the_library_agrees(
    db: Session, world: World, owner: User, fits: Fits
) -> None:
    part = add(
        db, owner, fits("Chevrolet", "Chevelle", 1970, 1971), fits("Pontiac", "GTO", 1970, 1970)
    )
    world.link(owner, part.id, world.chevelle(1970, 1972))
    world.arrive(car("BOTH", 1970), car("MINE", 1972), car("LIB", 1970, "PONTIAC", "GTO"))
    match_pending(db)
    assert reasons(db) == {
        "BOTH": (True, "Test book, p. 1"),
        "MINE": (True, None),
        "LIB": (False, "Test book, p. 1"),
    }


def test_the_surest_source_is_the_one_given(
    db: Session, world: World, owner: User, fits: Fits
) -> None:
    part = add(
        db, owner,
        fits("Chevrolet", "Chevelle", 1970, 1970, source_kind="secondhand", source="Forum"),
        fits("Chevrolet", "Chevelle", 1970, 1970, source_kind="factory_book", source="Book"),
        fits("Chevrolet", "Chevelle", 1970, 1970, source_kind="first_hand", source="Swapped"),
    )  # fmt: skip
    world.link(owner, part.id)
    world.arrive(car("A", 1970))
    match_pending(db)
    assert reasons(db) == {"A": (False, "Book")}


def test_a_fitments_body_style_narrows_it(
    db: Session, world: World, owner: User, fits: Fits
) -> None:
    hardtop = world.body("2DR-HT")
    part = add(db, owner, fits("Chevrolet", "Chevelle", 1970, 1970, body_style_id=hardtop))
    world.link(owner, part.id)
    world.arrive(car("YES", body="2DR HT"), car("NO", body="WAGON"), car("BLANK"))
    match_pending(db)
    found = db.scalars(select(NotificationMatch)).all()
    assert {m.notification.yard_vehicle.external_id: m.unconfirmed for m in found} == {
        "YES": False,
        "BLANK": True,
    }


def test_correcting_a_fitment_rechecks_cars_without_alerting_twice(
    db: Session, world: World, owner: User, fits: Fits
) -> None:
    chevelle, gto = fits("Chevrolet", "Chevelle", 1970, 1970), fits("Pontiac", "GTO", 1970, 1970)
    part = add(db, owner, chevelle, gto)
    world.link(owner, part.id)
    world.arrive(car("A", 1970), car("B", 1970, "PONTIAC", "GTO"))
    match_pending(db)
    assert send_pending(db, Outbox()).notifications == 2

    edit(db, owner, part, chevelle)  # the GTO turned out to be wrong
    assert world.alerts(owner) == ["A"]
    edit(db, owner, part, chevelle, gto)  # and then right after all
    assert world.alerts(owner) == ["A", "B"]
    assert db.scalar(select(func.count(Notification.id))) == 2
    assert send_pending(db, Outbox()).emails == 0


def test_a_departed_car_keeps_the_reason_it_was_given(
    db: Session, world: World, owner: User, fits: Fits
) -> None:
    part = add(db, owner, fits("Chevrolet", "Chevelle", 1970, 1970, source="Old claim"))
    world.link(owner, part.id)
    world.arrive(car("GONE", 1970))
    match_pending(db)
    world.arrive(car("ELSE", 1999, "FORD", "TAURUS"))
    edit(db, owner, part, fits("Pontiac", "GTO", 1970, 1970))
    assert reasons(db) == {"GONE": (False, "Old claim")}


def test_saving_the_same_fitments_changes_nothing(
    db: Session, world: World, owner: User, fits: Fits
) -> None:
    fitment = fits("Chevrolet", "Chevelle", 1970, 1970)
    part = add(db, owner, fitment)
    before = part.fitments[0].id
    edit(db, owner, part, fitment)
    assert db.scalars(select(PartFitment.id)).all() == [before]


def test_deleting_an_account_with_linked_parts_works(
    db: Session, world: World, owner: User, fits: Fits
) -> None:
    part = add(db, owner, fits("Chevrolet", "Chevelle", 1970, 1970))
    world.link(owner, part.id)
    world.arrive(car("A", 1970))
    match_pending(db)
    db.delete(owner)
    db.commit()
    assert db.scalar(select(func.count(InterchangePart.id))) == 0


# --- the email ---------------------------------------------------------------------------


def test_the_email_says_why_and_what_to_check(
    db: Session, world: World, owner: User, fits: Fits
) -> None:
    part = add(
        db, owner,
        fits("Chevrolet", "Chevelle", 1970, 1970, source_kind="secondhand", source="A forum",
             check_note="Gear ratio on the tag"),
        fits("Pontiac", "GTO", 1970, 1970),
    )  # fmt: skip
    world.link(owner, part.id)
    world.arrive(car("A", 1970), car("B", 1970, "PONTIAC", "GTO"))
    match_pending(db)
    outbox = Outbox()
    send_pending(db, outbox)
    body = text_of(outbox.sent[0])
    assert (
        "Not a car you listed. Same part: Axle (reported, not confirmed). Source: A forum" in body
    )
    assert "Check on the car: Gear ratio on the tag" in body
    assert "(from the factory parts book). Source: Test book, p. 1" in body
    assert "Compare it with yours before you pay" in body


def test_sample_matches_say_so_in_the_email(db: Session, world: World, owner: User) -> None:
    load_samples(db)
    world.link(owner, db.scalars(select(InterchangePart.id)).one())
    world.arrive(car("A", 1980, "CHEVY", "MONTE CARLO"))
    match_pending(db)
    outbox = Outbox()
    send_pending(db, outbox)
    assert "SAMPLE DATA, not a real fitment" in text_of(outbox.sent[0])


# --- the files ---------------------------------------------------------------------------


def _spec(*fitments: dict[str, Any], slug: str = "axle", name: str = "Axle") -> LibrarySpec:
    base = {"source_kind": "factory_book", "source": "Test book, p. 1"}
    return LibrarySpec.model_validate(
        {"parts": [{"slug": slug, "name": name, "fitments": [{**base, **f} for f in fitments]}]}
    )


W100 = {"make": "Dodge", "model": "W100", "years": [1973, 1974]}


def test_the_committed_library_loads_and_holds_no_samples(db: Session) -> None:
    assert load_library(db) == len(read_library().parts)
    assert load_samples(db) == len(read_library(SAMPLE_PATH).parts) > 0
    for part in read_library(SAMPLE_PATH).parts:
        assert part.name.startswith("SAMPLE ")
        assert all("Invented" in f.source for f in part.fitments)


def test_one_entry_can_name_several_vehicles(db: Session) -> None:
    both = {"vehicles": {"Dodge": ["W100", "D100"]}, "years": [1973, 1973], "check": "Lugs"}
    load_library(db, _spec(both))
    rows = db.scalars(select(PartFitment)).all()
    assert len({f.model_id for f in rows}) == 2
    assert {(f.source, f.check_note) for f in rows} == {("Test book, p. 1", "Lugs")}


@pytest.mark.parametrize("extra", [{"vehicles": {"Dodge": ["D100"]}}, {"model": None}])
def test_an_entry_names_vehicles_one_way(extra: dict[str, Any]) -> None:
    with pytest.raises(ValidationError, match="not both"):
        _spec({**W100, **extra})


def test_samples_never_load_in_production(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "env", "prod")
    assert load_samples(db) == 0
    assert db.scalar(select(func.count(InterchangePart.id))) == 0


def test_a_sample_cannot_pass_as_real_or_the_other_way_round(db: Session) -> None:
    with pytest.raises(interchange.InterchangeValidationError, match="SAMPLE"):
        load_library(db, _spec(W100, name="SAMPLE axle"))
    with pytest.raises(interchange.InterchangeValidationError, match="SAMPLE"):
        load_samples(db, _spec(W100))
    load_library(db, _spec(W100))
    with pytest.raises(interchange.InterchangeValidationError, match="both"):
        load_samples(db, _spec(W100, name="SAMPLE axle"))


def test_loading_is_idempotent_and_follows_the_file(db: Session, world: World, owner: User) -> None:
    load_library(db, _spec(W100))
    part_id, fitment_id = db.execute(select(PartFitment.interchange_part_id, PartFitment.id)).one()
    load_library(db, _spec(W100))
    assert db.scalars(select(PartFitment.id)).all() == [fitment_id]

    world.link(owner, part_id)
    world.arrive(car("A", 1973, "DODGE", "W100"))
    match_pending(db)
    assert world.alerts(owner) == ["A"]

    load_library(db, LibrarySpec(parts=[]))  # withdrawn
    match_pending(db)
    assert world.alerts(owner) == []
    load_library(db, _spec(W100))  # and back
    match_pending(db)
    assert world.alerts(owner) == ["A"]
    assert db.scalars(select(InterchangePart.id)).all() == [part_id]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"model": "W1000"}, "no Dodge W1000"),
        ({"years": [1940, 1941]}, "wasn't built"),
        ({"body_style": "SPACESHIP"}, "unknown body style"),
    ],
)
def test_bad_library_entries_are_refused(db: Session, change: dict[str, Any], message: str) -> None:
    with pytest.raises(interchange.InterchangeValidationError, match=message):
        load_library(db, _spec({**W100, **change}))


def test_the_database_insists_on_a_source(db: Session, owner: User, fits: Fits) -> None:
    part = add(db, owner, fits("Dodge", "W100", 1973, 1973))
    make_id, model_id = model_ids(db, "Dodge", "W100")
    db.add(
        PartFitment(
            interchange_part_id=part.id, make_id=make_id, model_id=model_id,
            year_start=1973, year_end=1973, source_kind="factory_book", source="  ",
        )
    )  # fmt: skip
    with pytest.raises(IntegrityError, match="source_given"):
        db.flush()


# --- the API -----------------------------------------------------------------------------


def _body(db: Session, **fitment: Any) -> dict[str, Any]:
    make_id, model_id = model_ids(db, "Dodge", "W100")
    return {
        "name": "Rear axle",
        "part_number": "123",
        "fitments": [
            {
                "make_id": make_id, "model_id": model_id, "year_start": 1973, "year_end": 1974,
                "source_kind": "first_hand", "source": "I compared them, May 2026", **fitment,
            }
        ],
    }  # fmt: skip


def test_add_link_and_delete_through_the_api(
    api: TestClient, db: Session, auth_headers: dict[str, str]
) -> None:
    made = api.post(API, json=_body(db), headers=auth_headers)
    assert made.status_code == 201, made.text
    part = made.json()
    (fitment,) = part["fitments"]
    assert fitment["summary"] == "Dodge W100, 1973–1974"
    assert (fitment["confidence"], part["is_shared"], part["is_sample"]) == ("medium", False, False)

    # A library part is enough by itself: no vehicles need listing.
    wanted = api.post(
        WANTED, json={"name": "Axle", "interchange_part_id": part["id"]}, headers=auth_headers
    )
    assert wanted.status_code == 201, wanted.text
    assert wanted.json()["criteria"] == []
    assert wanted.json()["interchange_part"]["name"] == "Rear axle"

    refused = api.delete(f"{API}/{part['id']}", headers=auth_headers)
    assert refused.status_code == 409 and "Axle" in refused.json()["detail"]
    # Taking the link away would leave nothing to match.
    url = f"{WANTED}/{wanted.json()['id']}"
    assert (
        api.patch(url, json={"interchange_part_id": None}, headers=auth_headers).status_code == 422
    )
    assert api.delete(url, headers=auth_headers).status_code == 204
    assert api.delete(f"{API}/{part['id']}", headers=auth_headers).status_code == 204
    assert api.get(API, headers=auth_headers).json() == []
    assert api.get(f"{API}/{part['id']}", headers=auth_headers).status_code == 404


def test_switching_between_vehicles_and_a_library_part(
    api: TestClient, db: Session, auth_headers: dict[str, str]
) -> None:
    part_id = api.post(API, json=_body(db), headers=auth_headers).json()["id"]
    make_id, model_id = model_ids(db, "Dodge", "W100")
    vehicle = {"make_id": make_id, "model_id": model_id, "year_start": 1973, "year_end": 1973}
    wanted = api.post(WANTED, json={"name": "Axle", "criteria": [vehicle]}, headers=auth_headers)
    url = f"{WANTED}/{wanted.json()['id']}"

    linked = api.patch(
        url, json={"interchange_part_id": part_id, "criteria": []}, headers=auth_headers
    )
    assert linked.status_code == 200, linked.text
    assert linked.json()["criteria"] == [] and linked.json()["interchange_part"]["id"] == part_id
    renamed = api.patch(url, json={"name": "New name"}, headers=auth_headers).json()
    assert renamed["interchange_part"]["id"] == part_id  # untouched by an unrelated edit
    back = api.patch(
        url, json={"interchange_part_id": None, "criteria": [vehicle]}, headers=auth_headers
    )
    assert back.json()["interchange_part"] is None and len(back.json()["criteria"]) == 1


def test_a_wanted_part_needs_vehicles_or_a_library_part(
    api: TestClient, auth_headers: dict[str, str]
) -> None:
    res = api.post(WANTED, json={"name": "Axle"}, headers=auth_headers)
    assert res.status_code == 422 and "library" in res.json()["detail"]


@pytest.mark.parametrize(
    "change",
    [
        {"source": "  "},
        {"source_kind": "sample"},
        {"source_url": "javascript:alert(1)"},
        {"year_start": 1940, "year_end": 1941},
        {"year_start": 1974, "year_end": 1973},
        {"body_style_id": 99999},
        {"model_id": 99999},
        {"model_id": None},
    ],
)
def test_unsourced_or_impossible_fitments_are_refused(
    api: TestClient, db: Session, auth_headers: dict[str, str], change: dict[str, Any]
) -> None:
    assert api.post(API, json=_body(db, **change), headers=auth_headers).status_code == 422


def test_other_peoples_parts_are_private_and_shared_ones_read_only(
    api: TestClient, db: Session, auth_headers: dict[str, str], make_user: UserFactory
) -> None:
    mine = api.post(API, json=_body(db), headers=auth_headers).json()["id"]
    theirs = {"Authorization": f"Bearer {create_access_token(make_user().id)}"}
    assert api.get(API, headers=theirs).json() == []
    for call in (
        api.get(f"{API}/{mine}", headers=theirs),
        api.put(f"{API}/{mine}", json=_body(db), headers=theirs),
        api.delete(f"{API}/{mine}", headers=theirs),
    ):
        assert call.status_code == 404
    link = api.post(WANTED, json={"name": "X", "interchange_part_id": mine}, headers=theirs)
    assert link.status_code == 422
    assert api.get(API).status_code == 401

    load_library(db, _spec(W100))
    (shared,) = api.get(API, headers=theirs).json()
    assert shared["is_shared"] and shared["fitments"][0]["confidence"] == "high"
    assert api.put(f"{API}/{shared['id']}", json=_body(db), headers=theirs).status_code == 403
    assert api.delete(f"{API}/{shared['id']}", headers=theirs).status_code == 403


def test_the_match_feed_explains_itself(
    api: TestClient, db: Session, world: World, owner: User, auth_headers: dict[str, str]
) -> None:
    body = _body(db, check_note="Lug count", source_url="https://example.com/book")
    part_id = api.post(API, json=body, headers=auth_headers).json()["id"]
    world.link(owner, part_id)
    world.arrive(car("A", 1973, "DODGE", "W100"))
    match_pending(db)
    (match,) = api.get("/api/v1/matches", headers=auth_headers).json()["items"]
    (reason,) = match["parts"]
    assert reason["listed"] is False
    assert reason["fit"] == {
        "part_name": "Rear axle",
        "confidence": "medium",
        "source": "I compared them, May 2026",
        "source_url": "https://example.com/book",
        "check_note": "Lug count",
    }


def test_wanted_parts_linked_to_a_withdrawn_part_say_so(
    api: TestClient, db: Session, owner: User, auth_headers: dict[str, str]
) -> None:
    load_library(db, _spec(W100))
    part_id = db.scalars(select(InterchangePart.id)).one()
    api.post(WANTED, json={"name": "X", "interchange_part_id": part_id}, headers=auth_headers)
    load_library(db, LibrarySpec(parts=[]))
    (wanted,) = api.get(WANTED, headers=auth_headers).json()
    assert wanted["interchange_part"]["is_retired"] is True
    assert wanted["interchange_part"]["fitments"] == []
    assert db.scalar(select(func.count(WantedPart.id))) == 1


def test_the_whole_library_is_sent_compressed(
    db: Session, api: TestClient, auth_headers: dict[str, str]
) -> None:
    load_library(db)
    response = api.get(API, headers=auth_headers)
    assert response.headers["content-encoding"] == "gzip"
    assert len(response.json()) == len(read_library().parts)
