"""The match feed: what's listed, filtered, counted, and kept private."""

from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models.user import User
from app.services.matching import match_pending
from app.services.users import set_location
from app.sources.base import SourceVehicle
from tests.conftest import UserFactory, YardFactory
from tests.test_matching import COS, DENVER, World, car

URL = "/api/v1/matches"


@pytest.fixture
def world(db: Session, make_yard: YardFactory) -> World:
    return World(db, make_yard(name="Tumbleweed Auto"))


@pytest.fixture
def owner(db: Session, user: User) -> User:
    return set_location(db, user, radius_miles=50, lat=COS[0], lng=COS[1])


class Feed:
    def __init__(self, api: TestClient, headers: dict[str, str]) -> None:
        self.api, self.headers = api, headers

    def page(self, **params: Any) -> dict[str, Any]:
        resp = self.api.get(URL, headers=self.headers, params=params)
        assert resp.status_code == 200, resp.text
        body: dict[str, Any] = resp.json()
        return body

    def stock(self, **params: Any) -> list[str]:
        return [m["vehicle"]["external_id"] for m in self.page(**params)["items"]]

    def summary(self) -> dict[str, Any]:
        body: dict[str, Any] = self.api.get(f"{URL}/summary", headers=self.headers).json()
        return body

    def seen(self, *ids: int) -> int:
        return self.api.post(
            f"{URL}/seen", headers=self.headers, json={"ids": list(ids)}
        ).status_code


@pytest.fixture
def feed(api: TestClient, auth_headers: dict[str, str]) -> Feed:
    return Feed(api, auth_headers)


def test_requires_sign_in(api: TestClient) -> None:
    assert api.get(URL).status_code == 401
    assert api.get(f"{URL}/summary").status_code == 401


def test_a_new_user_has_no_matches(feed: Feed) -> None:
    assert feed.page() == {"items": [], "total": 0, "limit": 25, "offset": 0}
    assert feed.summary() == {"total": 0, "unseen": 0, "several": 0, "by_yard": []}


def test_a_match_carries_the_car_yard_and_parts(world: World, owner: User, feed: Feed) -> None:
    world.arrive(
        SourceVehicle(external_id="T-9", year=1970, make="CHEVY", model="CHEVELLE",
                      color="RED", row="12", stall="4")
    )  # fmt: skip
    sure = world.want(owner, world.chevelle())
    unsure = world.want(owner, world.chevelle(body_style_id=world.body("2DR-HT")))

    (match,) = feed.page()["items"]
    vehicle, yard = match["vehicle"], match["yard"]
    assert (vehicle["year"], vehicle["make"], vehicle["model"]) == (1970, "Chevrolet", "Chevelle")
    assert (vehicle["color"], vehicle["row"], vehicle["stall"]) == ("RED", "12", "4")
    assert yard["name"] == "Tumbleweed Auto" and 14 < yard["distance_miles"] < 16
    assert match["parts"] == [
        {"id": sure.id, "name": "Part", "unconfirmed": False, "listed": True, "fit": None},
        {"id": unsure.id, "name": "Part", "unconfirmed": True, "listed": True, "fit": None},
    ]


def test_newest_arrivals_come_first_and_pages_are_stable(
    world: World, owner: User, feed: Feed
) -> None:
    world.arrive(car("A"))
    world.arrive(car("A"), car("B"))
    world.arrive(car("A"), car("B"), car("C"))
    world.want(owner, world.chevelle())
    assert feed.stock() == ["C", "B", "A"]
    assert feed.stock(limit=2) == ["C", "B"]
    assert feed.stock(limit=2, offset=2) == ["A"]
    assert feed.page(limit=1)["total"] == 3


def test_the_yards_own_arrival_date_decides_the_order(
    world: World, owner: User, feed: Feed
) -> None:
    def arrived(stock: str, day: int) -> SourceVehicle:
        return SourceVehicle(
            external_id=stock, year=1970, make="CHEVY", model="CHEVELLE",
            arrived_on=date(2026, 11, day),
        )  # fmt: skip

    world.arrive(arrived("MIDDLE", 15), arrived("NEWEST", 20), arrived("OLDEST", 10))
    world.want(owner, world.chevelle())
    assert feed.stock() == ["NEWEST", "MIDDLE", "OLDEST"]


def test_filters(
    db: Session, world: World, owner: User, feed: Feed, make_yard: YardFactory
) -> None:
    other = make_yard()
    world.arrive(car("C70", 1970), car("C71", 1971))
    world.arrive(car("ELSEWHERE", 1970), yard=other)
    seventy = world.want(owner, world.chevelle(1970, 1970))
    world.want(owner, world.chevelle(1971, 1971))
    assert set(feed.stock()) == {"C70", "C71", "ELSEWHERE"}
    assert set(feed.stock(wanted_part_id=seventy.id)) == {"C70", "ELSEWHERE"}
    assert feed.stock(wanted_part_id=seventy.id, yard=other.slug) == ["ELSEWHERE"]
    assert feed.summary() == {
        "total": 3,
        "unseen": 3,
        "several": 0,
        "by_yard": [
            {"yard_id": world.yard.id, "count": 2},
            {"yard_id": other.id, "count": 1},
        ],
    }


def test_departed_cars_are_listed_only_on_request(
    db: Session, world: World, owner: User, feed: Feed
) -> None:
    world.want(owner, world.chevelle())
    world.arrive(car("GONE"), car("HERE"))
    match_pending(db)
    world.arrive(car("HERE"))
    assert feed.stock() == ["HERE"]
    assert feed.summary()["total"] == 1
    items = feed.page(include_departed=True)["items"]
    assert {m["vehicle"]["external_id"]: m["vehicle"]["removed_at"] is None for m in items} == {
        "GONE": False,
        "HERE": True,
    }


def test_paused_parts_drop_out_of_the_feed(world: World, owner: User, feed: Feed) -> None:
    world.arrive(car("A"))
    paused = world.want(owner, world.chevelle())
    kept = world.want(owner, world.platform("GM-A", 1968, 1972))
    world.edit(owner, paused, is_active=False)
    (match,) = feed.page()["items"]
    assert [p["id"] for p in match["parts"]] == [kept.id]
    world.edit(owner, kept, is_active=False)
    assert feed.page()["total"] == 0 == feed.summary()["total"]


def test_moving_away_clears_yards_out_of_range(
    db: Session, world: World, owner: User, feed: Feed
) -> None:
    world.arrive(car("A"))
    world.want(owner, world.chevelle())
    assert feed.stock() == ["A"]
    set_location(db, owner, radius_miles=50, lat=DENVER[0], lng=DENVER[1])
    assert feed.stock() == []


def test_users_see_only_their_own_matches(
    db: Session, world: World, owner: User, api: TestClient, make_user: UserFactory
) -> None:
    world.arrive(car("A"))
    part = world.want(owner, world.chevelle())
    stranger = set_location(db, make_user(), radius_miles=50, lat=COS[0], lng=COS[1])
    other = Feed(api, {"Authorization": f"Bearer {create_access_token(stranger.id)}"})
    assert other.stock() == [] == other.stock(wanted_part_id=part.id)
    assert other.summary()["total"] == 0


def test_a_car_is_new_until_seen_and_stays_seen(
    db: Session, world: World, owner: User, feed: Feed
) -> None:
    part = world.want(owner, world.chevelle())
    world.arrive(car("A"), car("B"))
    match_pending(db)
    first = feed.page()["items"][0]
    assert first["is_new"] and feed.summary()["unseen"] == 2
    assert feed.seen(first["id"]) == 204
    assert {m["id"]: m["is_new"] for m in feed.page()["items"]}[first["id"]] is False
    assert feed.summary()["unseen"] == 1
    # Editing the part rebuilds its reasons, which doesn't make the same car news again.
    world.edit(owner, part, criteria=[world.chevelle(1969, 1971)])
    assert feed.summary()["unseen"] == 1
    # A car that has left isn't news either.
    world.arrive(car("A"))
    world.arrive()
    assert feed.summary()["unseen"] == 0


def test_nobody_can_mark_someone_elses_matches(
    db: Session, world: World, owner: User, api: TestClient, feed: Feed, make_user: UserFactory
) -> None:
    world.arrive(car("A"))
    world.want(owner, world.chevelle())
    stranger = Feed(api, {"Authorization": f"Bearer {create_access_token(make_user().id)}"})
    assert stranger.seen(feed.page()["items"][0]["id"]) == 204
    assert feed.summary()["unseen"] == 1
    assert api.post(f"{URL}/seen", json={"ids": [1]}).status_code == 401


def test_cars_with_several_wanted_parts_can_be_picked_out(
    world: World, owner: User, feed: Feed
) -> None:
    world.want(owner, world.chevelle(1968, 1972))
    second = world.want(owner, world.chevelle(1970, 1972))
    third = world.want(owner, world.chevelle(1971, 1971))
    world.arrive(car("THREE", 1971))
    world.arrive(car("THREE", 1971), car("TWO", 1970))
    world.arrive(car("THREE", 1971), car("TWO", 1970), car("ONE", 1968))
    match_pending(world.db)
    assert feed.stock() == ["ONE", "TWO", "THREE"]
    assert feed.stock(several=True) == ["THREE", "TWO"]  # most parts first
    assert feed.stock(several=True, wanted_part_id=third.id) == ["THREE"]
    assert feed.page(several=True, limit=1)["total"] == 2 == feed.summary()["several"]
    # A paused part isn't wanted, so it doesn't count.
    world.edit(owner, second, is_active=False)
    assert feed.stock(several=True) == ["THREE"]
    assert feed.summary()["several"] == 1
