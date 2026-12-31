"""Matching: which cars match which parts, once per car, driven by database markers."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import patch

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.db.geo import make_point
from app.models.catalog import BodyStyle, Engine, Make, Model, Platform
from app.models.notification import Notification, NotificationMatch
from app.models.user import User
from app.models.wanted import WantedPart
from app.models.yard import Yard, YardVehicle
from app.services import wanted
from app.services.catalog import CatalogIndex
from app.services.ingestion import ingest_yard
from app.services.matching import match_pending
from app.services.users import set_location
from app.services.wanted import CriterionInput
from app.sources.base import SourceVehicle
from tests.conftest import UserFactory, YardFactory
from tests.test_ingestion import StaticAdapter

NOW = datetime(2026, 12, 3, 12, tzinfo=UTC)
COS = (39.060887, -104.819136)  # ~15 miles from the default test yard
DENVER = (39.751, -104.997)  # ~62 miles from it


def car(stock: str = "A", year: int = 1970, make: str = "CHEVY", model: str = "CHEVELLE",
        body: str | None = None) -> SourceVehicle:  # fmt: skip
    return SourceVehicle(external_id=stock, year=year, make=make, model=model, body=body)


class World:
    """One yard and shorthand for changing what's in it and who wants what."""

    def __init__(self, db: Session, yard: Yard) -> None:
        self.db, self.yard, self.clock = db, yard, NOW

    def arrive(self, *cars: SourceVehicle, yard: Yard | None = None) -> None:
        self.clock += timedelta(hours=1)
        target = yard or self.yard
        result = ingest_yard(
            self.db, target.id, now=self.clock, adapter=StaticAdapter(list(cars)), force=True
        )
        assert result.status == "succeeded"

    def want(self, user: User, *criteria: CriterionInput, active: bool = True) -> WantedPart:
        return wanted.create_part(
            self.db, user, CatalogIndex.load(self.db),
            name="Part", notes=None, is_active=active, criteria=criteria,
        )  # fmt: skip

    def link(self, user: User, interchange_part_id: int, *criteria: CriterionInput) -> WantedPart:
        return wanted.create_part(
            self.db, user, CatalogIndex.load(self.db),
            name="Part", notes=None, is_active=True, criteria=criteria,
            interchange_part_id=interchange_part_id,
        )  # fmt: skip

    def edit(self, user: User, part: WantedPart, **fields: Any) -> None:
        idx = CatalogIndex.load(self.db)
        wanted.update_part(self.db, user, idx, part.id, fields_set=set(fields), **fields)

    def alerts(self, user: User) -> list[str]:
        """Stock numbers the user has been alerted to, with a current reason."""
        return list(
            self.db.scalars(
                select(YardVehicle.external_id)
                .join(Notification, Notification.yard_vehicle_id == YardVehicle.id)
                .where(Notification.user_id == user.id, Notification.matches.any())
                .order_by(YardVehicle.external_id)
            )
        )

    def unconfirmed(self) -> list[bool]:
        return list(self.db.scalars(select(NotificationMatch.unconfirmed)))

    def _id(self, model: Any, *where: Any) -> int:
        found = self.db.scalar(select(model.id).where(*where))
        assert isinstance(found, int)
        return found

    def chevelle(self, start: int = 1968, end: int = 1972, **extra: int) -> CriterionInput:
        make = self._id(Make, Make.name == "Chevrolet")
        model = self._id(Model, Model.make_id == make, Model.name == "Chevelle")
        return CriterionInput(start, end, make_id=make, model_id=model, **extra)

    def make(self, name: str, start: int, end: int) -> CriterionInput:
        return CriterionInput(start, end, make_id=self._id(Make, Make.name == name))

    def platform(self, code: str, start: int, end: int) -> CriterionInput:
        return CriterionInput(start, end, platform_id=self._id(Platform, Platform.code == code))

    def body(self, code: str) -> int:
        return self._id(BodyStyle, BodyStyle.code == code)


@pytest.fixture
def world(db: Session, make_yard: YardFactory) -> World:
    return World(db, make_yard())


@pytest.fixture
def owner(db: Session, make_user: UserFactory) -> Callable[..., User]:
    def _make(at: tuple[float, float] = COS, radius: float = 50) -> User:
        user = make_user()
        return set_location(db, user, radius_miles=radius, lat=at[0], lng=at[1])

    return _make


Owner = Callable[..., User]


# --- what matches ----------------------------------------------------------------------


def test_new_arrivals_matching_a_model_and_years_alert(
    db: Session, world: World, owner: Owner
) -> None:
    user = owner()
    world.want(user, world.chevelle(1968, 1972))
    world.arrive(
        car("OLD", 1967), car("FIRST", 1968), car("LAST", 1972), car("NEW", 1973),
        car("OTHER", 1970, "CHEVY", "CAMARO"),
    )  # fmt: skip
    assert match_pending(db).notifications == 2
    assert world.alerts(user) == ["FIRST", "LAST"]


def test_platform_criteria_span_makes_and_respect_generations(
    db: Session, world: World, owner: Owner
) -> None:
    user = owner()
    world.want(user, world.platform("GM-A", 1968, 1985))
    world.arrive(
        car("CHEVELLE"), car("GTO", 1970, "PONTIAC", "GTO"),
        car("MONTE-A", 1975, "CHEVY", "MONTE CARLO"),
        car("MONTE-G", 1980, "CHEVY", "MONTE CARLO"),  # G-body by then
        car("CAMARO", 1970, "CHEVY", "CAMARO"),
    )  # fmt: skip
    match_pending(db)
    assert world.alerts(user) == ["CHEVELLE", "GTO", "MONTE-A"]


def test_make_only_criteria_catch_cars_whose_model_is_unknown(
    db: Session, world: World, owner: Owner
) -> None:
    user = owner()
    world.want(user, world.make("Chevrolet", 1960, 1980))
    world.arrive(car("ODD", 1970, "CHEVY", "NOT A REAL MODEL"), car("FORD", 1970, "FORD", "F100"))
    match_pending(db)
    assert world.alerts(user) == ["ODD"]


def test_body_style_matches_conflicts_or_is_unconfirmed(
    db: Session, world: World, owner: Owner
) -> None:
    user = owner()
    code, other = db.scalars(
        select(BodyStyle).where(BodyStyle.code.in_(["2DR-HT", "CONV"])).order_by(BodyStyle.code)
    ).all()
    world.want(user, world.chevelle(body_style_id=code.id))
    world.arrive(car("YES", body=code.name), car("NO", body=other.name), car("BLANK"))
    match_pending(db)
    assert world.alerts(user) == ["BLANK", "YES"]
    assert sorted(world.unconfirmed()) == [False, True]


def test_an_engine_is_always_unconfirmed(db: Session, world: World, owner: Owner) -> None:
    engine = db.scalars(select(Engine.id)).first()
    assert engine is not None
    world.want(owner(), world.chevelle(engine_id=engine))
    world.arrive(car())
    match_pending(db)
    assert world.unconfirmed() == [True]


def test_one_confirmed_criterion_makes_the_part_confirmed(
    db: Session, world: World, owner: Owner
) -> None:
    world.want(
        owner(), world.chevelle(body_style_id=world.body("2DR-HT")), world.chevelle(1970, 1970)
    )
    world.arrive(car())
    match_pending(db)
    assert world.unconfirmed() == [False]


# --- who is alerted -----------------------------------------------------------------------


def test_only_users_in_range_with_an_active_part_are_alerted(
    db: Session, world: World, owner: Owner, make_user: UserFactory
) -> None:
    near, far, paused, homeless = owner(), owner(DENVER, 50), owner(), make_user()
    world.want(near, world.chevelle())
    world.want(far, world.chevelle())
    world.want(paused, world.chevelle(), active=False)
    world.want(homeless, world.chevelle())
    world.arrive(car())
    match_pending(db)
    assert [world.alerts(u) for u in (near, far, paused, homeless)] == [["A"], [], [], []]


def test_a_car_wanted_for_two_parts_is_one_notification_with_two_reasons(
    db: Session, world: World, owner: Owner
) -> None:
    user = owner()
    world.want(user, world.chevelle())
    world.want(user, world.platform("GM-A", 1968, 1972))
    world.arrive(car())
    assert match_pending(db).notifications == 1
    assert len(world.unconfirmed()) == 2


def test_inactive_yards_and_departed_cars_do_not_alert(
    db: Session, world: World, owner: Owner, make_yard: YardFactory
) -> None:
    user = owner()
    closed = make_yard(is_active=False)
    world.arrive(car("CLOSED"), yard=closed)
    world.arrive(car("GONE"), car("HERE"))
    world.arrive(car("HERE"))
    world.want(user, world.chevelle())
    match_pending(db)
    assert world.alerts(user) == ["HERE"]


# --- when matching runs ----------------------------------------------------------------------


def test_adding_a_part_matches_current_inventory_at_once(
    db: Session, world: World, owner: Owner
) -> None:
    user = owner()
    world.arrive(car())
    match_pending(db)
    world.want(user, world.chevelle())
    assert world.alerts(user) == ["A"]  # no sweep needed


def test_editing_a_part_rematches_it(db: Session, world: World, owner: Owner) -> None:
    user = owner()
    world.arrive(car("C70", 1970), car("C72", 1972))
    part = world.want(user, world.chevelle(1970, 1970))
    world.edit(user, part, criteria=[world.chevelle(1972, 1972)])
    assert world.alerts(user) == ["C72"]


def test_editing_a_part_drops_emailed_reasons_without_emailing_again(
    db: Session, world: World, owner: Owner
) -> None:
    user = owner()
    world.arrive(car("C70", 1970), car("C72", 1972))
    part = world.want(user, world.chevelle(1970, 1970))
    db.execute(update(Notification).values(email_claimed_at=NOW, emailed_at=NOW))
    world.edit(user, part, criteria=[world.chevelle(1972, 1972)])
    assert world.alerts(user) == ["C72"]
    world.edit(user, part, criteria=[world.chevelle(1970, 1970)])
    assert world.alerts(user) == ["C70"]
    unsent = select(YardVehicle.external_id).join(
        Notification, Notification.yard_vehicle_id == YardVehicle.id
    )
    assert db.scalars(unsent.where(Notification.emailed_at.is_(None))).all() == ["C72"]


def test_editing_a_part_keeps_the_history_of_departed_cars(
    db: Session, world: World, owner: Owner
) -> None:
    user = owner()
    world.arrive(car("GONE", 1970), car("HERE", 1972))
    part = world.want(user, world.chevelle(1970, 1972))
    world.arrive(car("HERE", 1972))
    world.edit(user, part, criteria=[world.chevelle(1971, 1972)])
    assert world.alerts(user) == ["GONE", "HERE"]


def test_resuming_a_paused_part_catches_up(db: Session, world: World, owner: Owner) -> None:
    user = owner()
    part = world.want(user, world.chevelle(), active=False)
    world.arrive(car())
    match_pending(db)
    assert world.alerts(user) == []
    world.edit(user, part, is_active=True)
    assert world.alerts(user) == ["A"]


def test_moving_or_widening_the_radius_catches_up(db: Session, world: World, owner: Owner) -> None:
    user = owner(DENVER, 50)
    world.arrive(car())
    world.want(user, world.chevelle())
    assert world.alerts(user) == []
    set_location(db, user, radius_miles=100, lat=DENVER[0], lng=DENVER[1])
    assert world.alerts(user) == ["A"]


def test_renaming_a_part_does_not_rematch(db: Session, world: World, owner: Owner) -> None:
    user = owner()
    part = world.want(user, world.chevelle())
    before = db.scalar(select(WantedPart.matched_at).where(WantedPart.id == part.id))
    world.edit(user, part, name="Renamed")
    after = db.scalar(select(WantedPart.matched_at).where(WantedPart.id == part.id))
    assert before is not None and before == after


def test_matching_does_not_look_like_an_edit(db: Session, world: World, owner: Owner) -> None:
    part = world.want(owner(), world.chevelle())
    db.execute(
        update(WantedPart)
        .values(updated_at=NOW, matched_at=None)
        .execution_options(synchronize_session=False)
    )
    match_pending(db)
    row = db.execute(
        select(WantedPart.updated_at, WantedPart.matched_at).where(WantedPart.id == part.id)
    ).one()
    assert row.updated_at == NOW and row.matched_at is not None


def test_saving_a_part_survives_a_matching_failure(db: Session, world: World, owner: Owner) -> None:
    user = owner()
    world.arrive(car())
    failure = OperationalError("SELECT", {}, Exception("connection lost"))
    with patch("app.services.matching._record_matches", side_effect=failure):
        part = world.want(user, world.chevelle())
    assert part.id is not None and world.alerts(user) == []
    match_pending(db)  # the marker survived, so the sweep picks it up
    assert world.alerts(user) == ["A"]


# --- never twice, never lost --------------------------------------------------------------


def test_matching_again_creates_nothing_new(db: Session, world: World, owner: Owner) -> None:
    user = owner()
    world.want(user, world.chevelle())
    world.arrive(car())
    assert match_pending(db).notifications == 1
    db.execute(update(YardVehicle).values(matched_at=None))
    db.execute(update(WantedPart).values(matched_at=None))
    again = match_pending(db)
    assert (again.vehicles, again.parts, again.notifications) == (1, 1, 0)


def test_reingesting_an_unchanged_car_does_not_rematch_it(
    db: Session, world: World, owner: Owner
) -> None:
    world.want(owner(), world.chevelle())
    world.arrive(car())
    match_pending(db)
    world.arrive(car())
    assert match_pending(db).vehicles == 0


def test_a_listing_that_gains_a_body_style_is_rechecked(
    db: Session, world: World, owner: Owner
) -> None:
    world.want(owner(), world.chevelle(body_style_id=world.body("2DR-HT")))
    world.arrive(car())
    match_pending(db)
    assert world.unconfirmed() == [True]
    name = db.scalar(select(BodyStyle.name).where(BodyStyle.code == "2DR-HT"))
    world.arrive(car(body=name))
    assert match_pending(db).notifications == 0
    assert world.unconfirmed() == [False]


def test_a_car_that_comes_back_is_matched_for_parts_added_meanwhile(
    db: Session, world: World, owner: Owner
) -> None:
    before, meanwhile = owner(), owner()
    world.want(before, world.chevelle())
    world.arrive(car("A"), car("B", 1990, "FORD", "MUSTANG"))
    match_pending(db)
    world.arrive(car("B", 1990, "FORD", "MUSTANG"))  # A drops out of the feed
    world.want(meanwhile, world.chevelle())
    world.arrive(car("A"), car("B", 1990, "FORD", "MUSTANG"))
    assert match_pending(db).notifications == 1  # only the user who hasn't heard
    assert world.alerts(before) == world.alerts(meanwhile) == ["A"]


def test_work_larger_than_one_batch_is_finished(db: Session, world: World, owner: Owner) -> None:
    user = owner()
    world.want(user, world.chevelle())
    world.arrive(*(car(f"S{i}") for i in range(7)))
    with patch("app.services.matching.VEHICLE_BATCH", 3):
        result = match_pending(db)
    assert (result.vehicles, result.notifications) == (7, 7)


def test_the_yard_edge_uses_the_users_own_radius(
    db: Session, world: World, make_user: UserFactory
) -> None:
    users = [make_user(), make_user()]
    for user, miles in zip(users, (60, 65), strict=True):
        user.home_location = make_point(*DENVER)
        user.search_radius_m = round(miles * 1609.344)
        db.commit()
        world.want(user, world.chevelle())
    world.arrive(car())
    match_pending(db)
    assert [world.alerts(u) for u in users] == [[], ["A"]]
