"""Shared library parts: who sees them, votes, and what a stranger's claim is worth."""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models.interchange import InterchangePart
from app.models.user import User
from app.services import interchange
from app.services.alerts import send_pending
from app.services.catalog import CatalogIndex
from app.services.matching import match_pending
from app.services.users import set_location
from tests.conftest import Fits, UserFactory, YardFactory
from tests.test_alerts import Outbox, text_of
from tests.test_interchange import API, WANTED
from tests.test_matching import COS, World, car

NewUser = Callable[[], User]


@pytest.fixture
def world(db: Session, make_yard: YardFactory) -> World:
    return World(db, make_yard())


@pytest.fixture
def someone(db: Session, make_user: UserFactory) -> NewUser:
    return lambda: set_location(db, make_user(), radius_miles=50, lat=COS[0], lng=COS[1])


def headers(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


def share(db: Session, owner: User, *fitments: Any, public: bool = True) -> InterchangePart:
    return interchange.create_part(
        db, owner, CatalogIndex.load(db),
        name="Axle", part_number="1", notes="n", fitments=fitments, is_public=public,
    )  # fmt: skip


def update(db: Session, owner: User, part: InterchangePart, *fitments: Any, **kw: Any) -> None:
    fields = {"name": "Axle", "part_number": "1", "notes": "n", "is_public": True, **kw}
    interchange.replace_part(db, owner, CatalogIndex.load(db), part.id, fitments=fitments, **fields)


def get(api: TestClient, viewer: User) -> Any:
    (part,) = api.get(API, headers=headers(viewer)).json()
    return part


def test_a_shared_part_is_usable_but_its_claims_are_unchecked(
    api: TestClient,
    db: Session,
    someone: NewUser,
    fits: Fits,
) -> None:
    owner, other = someone(), someone()
    part = share(db, owner, fits("Dodge", "W100", 1973, 1974, source_url="https://spam.example/"))
    mine, theirs = get(api, owner), get(api, other)
    assert mine["is_mine"] and mine["fitments"][0]["confidence"] == "high"
    assert mine["fitments"][0]["source_url"] == "https://spam.example/"
    # A stranger may say it's from the factory book. Nobody has checked, and links are dropped.
    assert not theirs["is_mine"] and theirs["fitments"][0]["confidence"] == "low"
    assert theirs["fitments"][0]["source_url"] is None
    assert "owner" not in str(theirs)
    body = {"name": "X", "fitments": []}
    assert api.delete(f"{API}/{part.id}", headers=headers(other)).status_code == 403
    assert api.put(f"{API}/{part.id}", json=body, headers=headers(other)).status_code == 422


def test_parts_are_private_unless_shared(
    api: TestClient,
    db: Session,
    someone: NewUser,
    fits: Fits,
) -> None:
    share(db, someone(), fits("Dodge", "W100", 1973, 1974), public=False)
    assert api.get(API, headers=headers(someone())).json() == []


def test_votes_confirm_dispute_and_can_be_taken_back(
    api: TestClient,
    db: Session,
    someone: NewUser,
    fits: Fits,
) -> None:
    owner, a, b, viewer = someone(), someone(), someone(), someone()
    part = share(db, owner, fits("Dodge", "W100", 1973, 1974))
    url = f"{API}/{part.id}/fitments/{part.fitments[0].id}/vote"

    def vote(user: User, fits_: bool | None) -> int:
        return api.put(url, json={"fits": fits_}, headers=headers(user)).status_code

    def state() -> tuple[str, int, int]:
        f = get(api, viewer)["fitments"][0]
        return f["confidence"], f["confirm_count"], f["dispute_count"]

    assert vote(owner, True) == 403  # not on your own
    assert vote(a, True) == vote(a, True) == 200  # twice is still one
    assert state() == ("low", 1, 0)
    assert get(api, a)["fitments"][0]["my_vote"] is True
    vote(b, True)
    assert state() == ("confirmed", 2, 0)
    vote(a, False)
    assert state() == ("disputed", 1, 1)
    vote(a, None)
    assert state() == ("low", 1, 0)
    assert api.put(f"{API}/{part.id}/fitments/0/vote", json={"fits": True},
                   headers=headers(a)).status_code == 404  # fmt: skip


def test_a_fitment_enough_people_dispute_stops_matching_for_others(
    db: Session,
    world: World,
    someone: NewUser,
    fits: Fits,
) -> None:
    owner, user, a, b = someone(), someone(), someone(), someone()
    part = share(db, owner, fits("Dodge", "W100", 1973, 1974))
    world.link(owner, part.id)
    world.link(user, part.id)
    world.arrive(car("A", 1973, "DODGE", "W100"))
    match_pending(db)
    fitment = part.fitments[0].id
    interchange.vote(db, a, part.id, fitment, False)
    match_pending(db)
    assert world.alerts(user) == ["A"]  # one voice isn't enough
    interchange.vote(db, b, part.id, fitment, False)
    match_pending(db)
    assert world.alerts(user) == []
    assert world.alerts(owner) == ["A"]


def test_editing_keeps_votes_only_for_the_same_claim(
    db: Session,
    someone: NewUser,
    fits: Fits,
) -> None:
    owner, a = someone(), someone()
    w100, d100 = fits("Dodge", "W100", 1973, 1974), fits("Dodge", "D100", 1973, 1974)
    part = share(db, owner, w100)
    interchange.vote(db, a, part.id, part.fitments[0].id, True)

    def confirms() -> list[int]:
        return [f.confirm_count for f in interchange.get_visible(db, owner, part.id).fitments]

    update(db, owner, part, w100, d100)
    assert confirms() == [1, 0]
    update(db, owner, part, fits("Dodge", "W100", 1973, 1979), d100)  # a wider claim
    assert confirms() == [0, 0]
    interchange.vote(db, a, part.id, interchange.get_visible(db, a, part.id).fitments[0].id, True)
    update(db, owner, part, fits("Dodge", "W100", 1973, 1979), d100, name="Something else")
    assert confirms() == [0, 0]


@pytest.mark.parametrize("how", ["unshare", "delete"])
def test_when_the_owner_withdraws_a_part_others_stop_matching(
    api: TestClient,
    db: Session,
    world: World,
    someone: NewUser,
    fits: Fits,
    how: str,
) -> None:
    owner, user = someone(), someone()
    fitment = fits("Dodge", "W100", 1973, 1974)
    part = share(db, owner, fitment)
    world.link(user, part.id)
    world.arrive(car("A", 1973, "DODGE", "W100"))
    match_pending(db)
    assert world.alerts(user) == ["A"]
    if how == "unshare":
        update(db, owner, part, fitment, is_public=False)
    else:
        # Not blocked by, and says nothing about, someone else's list.
        res = api.delete(f"{API}/{part.id}", headers=headers(owner))
        assert res.status_code == 204, res.text
    match_pending(db)
    assert world.alerts(user) == []
    (wanted,) = api.get(WANTED, headers=headers(user)).json()
    linked = wanted["interchange_part"]
    assert (linked["is_retired"], linked["fitments"], linked["notes"]) == (True, [], None)


def test_the_email_says_a_stranger_shared_it(
    db: Session,
    world: World,
    someone: NewUser,
    fits: Fits,
) -> None:
    owner, user = someone(), someone()
    part = share(db, owner, fits("Dodge", "W100", 1973, 1974))
    world.link(user, part.id)
    world.arrive(car("A", 1973, "DODGE", "W100"))
    match_pending(db)
    outbox = Outbox()
    send_pending(db, outbox)
    assert "(reported, not confirmed)" in text_of(outbox.sent[0])


def test_deleting_the_owner_leaves_other_peoples_lists(
    api: TestClient,
    db: Session,
    world: World,
    someone: NewUser,
    fits: Fits,
) -> None:
    owner, user = someone(), someone()
    world.link(user, share(db, owner, fits("Dodge", "W100", 1973, 1974)).id)
    db.delete(owner)
    db.commit()
    (wanted,) = api.get(WANTED, headers=headers(user)).json()
    assert wanted["interchange_part"] is None
