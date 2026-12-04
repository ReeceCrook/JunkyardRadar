"""FakeYardAdapter: deterministic, realistic, and moves through time. No database."""

from datetime import UTC, datetime, timedelta

import pytest

from app.sources.base import SourceError
from app.sources.fake.adapter import FakeYardAdapter

NOW = datetime(2026, 12, 3, 12, tzinfo=UTC)


def _ids(adapter: FakeYardAdapter, when: datetime) -> set[str]:
    return {v.external_id for v in adapter.fetch(when)}


def test_same_moment_gives_identical_inventory() -> None:
    a = FakeYardAdapter({"seed": "alpha"})
    b = FakeYardAdapter({"seed": "alpha"})  # a fresh instance, as in another process
    assert a.fetch(NOW) == b.fetch(NOW)


def test_different_seeds_give_different_yards() -> None:
    def cars(seed: str) -> list[tuple[int, str, str]]:
        return [(v.year, v.make, v.model) for v in FakeYardAdapter({"seed": seed}).fetch(NOW)]

    assert cars("alpha") != cars("beta")


def test_inventory_size_settles_near_arrivals_times_mean_stay() -> None:
    # 6/day × mean stay 45.5 days ≈ 273
    size = len(FakeYardAdapter({"seed": "alpha", "arrivals_per_day": 6}).fetch(NOW))
    assert 220 < size < 330


def test_before_the_yard_opens_it_is_empty() -> None:
    adapter = FakeYardAdapter({"seed": "alpha", "epoch": "2026-01-01"})
    assert adapter.fetch(datetime(2025, 12, 31, tzinfo=UTC)) == []


def test_cars_arrive_and_leave_over_time() -> None:
    adapter = FakeYardAdapter({"seed": "alpha"})
    today, later = _ids(adapter, NOW), _ids(adapter, NOW + timedelta(days=3))
    assert later - today, "expected arrivals over 3 days"
    assert today - later, "expected departures over 3 days"
    # Nothing comes back once it's gone.
    gone = today - later
    for day in range(4, 30):
        assert not gone & _ids(adapter, NOW + timedelta(days=day))


def test_vehicle_details_are_stable_while_in_the_yard() -> None:
    adapter = FakeYardAdapter({"seed": "alpha"})
    first = {v.external_id: v for v in adapter.fetch(NOW)}
    for v in adapter.fetch(NOW + timedelta(hours=12)):
        if v.external_id in first:
            assert v == first[v.external_id]


def test_vehicles_look_like_yard_listings() -> None:
    vehicles = FakeYardAdapter({"seed": "alpha", "stock_prefix": "RA"}).fetch(NOW)
    assert len({v.external_id for v in vehicles}) == len(vehicles)
    assert all(v.external_id.startswith("RA-") for v in vehicles)
    assert all(v.arrived_on is not None and v.arrived_on <= NOW.date() for v in vehicles)
    assert all(v.vin is None for v in vehicles)  # never fabricate VINs
    assert any(v.year < 1980 for v in vehicles), "expected some classics"
    assert sum(v.year >= 1995 for v in vehicles) > len(vehicles) / 2, "mostly modern"


@pytest.mark.parametrize(
    "config",
    [
        {},  # seed required
        {"seed": "x", "arrivals_per_day": 0},
        {"seed": "x", "stay_days": [30, 10]},
        {"seed": "x", "unknown_option": True},
    ],
)
def test_invalid_config_raises_source_error(config: dict[str, object]) -> None:
    with pytest.raises(SourceError):
        FakeYardAdapter(config)
