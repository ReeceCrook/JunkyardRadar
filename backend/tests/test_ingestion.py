"""Ingestion: idempotent upserts, arrivals, departures, guards, failures and locking."""

from datetime import UTC, date, datetime, timedelta
from typing import Any, ClassVar

import pytest
from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session

from app.models.yard import IngestionRun, Yard, YardVehicle
from app.services.ingestion import INGEST_LOCK_NAMESPACE, ingest_yard
from app.sources.base import SourceError, SourceVehicle
from app.sources.fake.adapter import FakeYardAdapter
from tests.conftest import YardFactory

NOW = datetime(2026, 12, 3, 12, tzinfo=UTC)


class StaticAdapter:
    """Returns whatever list it's given: lets tests script exact feeds."""

    source_type: ClassVar[str] = "static"

    def __init__(self, vehicles: list[SourceVehicle]) -> None:
        self.vehicles = vehicles

    def fetch(self, now: datetime) -> list[SourceVehicle]:
        return list(self.vehicles)


class FailingAdapter:
    source_type: ClassVar[str] = "failing"

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        pass

    def fetch(self, now: datetime) -> list[SourceVehicle]:
        raise SourceError("yard website returned 503")


def car(
    stock: str, year: int = 1970, make: str = "CHEVY", model: str = "CHEVELLE"
) -> SourceVehicle:
    return SourceVehicle(
        external_id=stock, year=year, make=make, model=model, row="12", stall="4",
        arrived_on=date(2026, 12, 1),
    )  # fmt: skip


def active(db: Session, yard: Yard) -> set[str]:
    return set(
        db.scalars(
            select(YardVehicle.external_id).where(
                YardVehicle.yard_id == yard.id, YardVehicle.removed_at.is_(None)
            )
        )
    )


def test_first_run_inserts_everything_and_records_the_run(
    db: Session, make_yard: YardFactory
) -> None:
    yard = make_yard()
    result = ingest_yard(db, yard.id, now=NOW, adapter=StaticAdapter([car("A"), car("B")]))

    assert (result.status, result.seen, result.new, result.removed) == ("succeeded", 2, 2, 0)
    assert len(result.new_vehicle_ids) == 2
    assert active(db, yard) == {"A", "B"}
    run = db.get(IngestionRun, result.run_id)
    assert run is not None and (run.status, run.new_count) == ("succeeded", 2)
    db.refresh(yard)
    assert yard.last_ingested_at == NOW


def test_rerunning_the_same_feed_changes_nothing(db: Session, make_yard: YardFactory) -> None:
    yard = make_yard()
    feed = StaticAdapter([car("A"), car("B")])
    ingest_yard(db, yard.id, now=NOW, adapter=feed)
    again = ingest_yard(db, yard.id, now=NOW + timedelta(minutes=15), adapter=feed)

    assert (again.new, again.removed, again.new_vehicle_ids) == (0, 0, [])
    rows = db.scalars(select(YardVehicle).where(YardVehicle.yard_id == yard.id)).all()
    assert len(rows) == 2
    assert all(r.first_seen_at == NOW for r in rows)  # preserved
    assert all(r.last_seen_at == NOW + timedelta(minutes=15) for r in rows)  # refreshed


def test_arrivals_and_departures_are_detected(db: Session, make_yard: YardFactory) -> None:
    yard = make_yard()
    ingest_yard(db, yard.id, now=NOW, adapter=StaticAdapter([car("A"), car("B"), car("C")]))
    later = NOW + timedelta(days=1)
    result = ingest_yard(
        db, yard.id, now=later, adapter=StaticAdapter([car("B"), car("C"), car("D")])
    )

    assert (result.new, result.removed) == (1, 1)
    assert active(db, yard) == {"B", "C", "D"}
    crushed = db.scalar(select(YardVehicle).where(YardVehicle.external_id == "A"))
    assert crushed is not None and crushed.removed_at == later
    new = db.get(YardVehicle, result.new_vehicle_ids[0])
    assert new is not None and new.external_id == "D"


def test_resolves_catalog_ids_and_keeps_raw_text(db: Session, make_yard: YardFactory) -> None:
    yard = make_yard()
    ingest_yard(
        db, yard.id, now=NOW, adapter=StaticAdapter([car("A", 1971, "CHEVROLET", "MALIBU")])
    )
    v = db.scalar(select(YardVehicle).where(YardVehicle.external_id == "A"))
    assert v is not None and v.model is not None
    assert v.model.name == "Chevelle"  # 1971 "MALIBU"
    assert (v.raw_make, v.raw_model) == ("CHEVROLET", "MALIBU")


def test_unresolved_vehicles_are_kept_and_counted(db: Session, make_yard: YardFactory) -> None:
    yard = make_yard()
    result = ingest_yard(
        db, yard.id, now=NOW, adapter=StaticAdapter([car("A"), car("B", 2005, "SATURN", "ION")])
    )
    assert (result.seen, result.unresolved) == (2, 1)
    saturn = db.scalar(select(YardVehicle).where(YardVehicle.external_id == "B"))
    assert saturn is not None and saturn.make_id is None and saturn.raw_make == "SATURN"


def test_a_vehicle_that_reappears_is_reactivated_not_new(
    db: Session, make_yard: YardFactory
) -> None:
    yard = make_yard()
    ingest_yard(db, yard.id, now=NOW, adapter=StaticAdapter([car("A"), car("B")]))
    ingest_yard(db, yard.id, now=NOW + timedelta(hours=1), adapter=StaticAdapter([car("B")]))
    back = ingest_yard(
        db, yard.id, now=NOW + timedelta(hours=2), adapter=StaticAdapter([car("A"), car("B")])
    )
    assert back.new == 0  # already alerted on, if anyone wanted it
    assert active(db, yard) == {"A", "B"}


def test_duplicate_stock_numbers_in_a_feed_are_collapsed(
    db: Session, make_yard: YardFactory
) -> None:
    yard = make_yard()
    result = ingest_yard(
        db, yard.id, now=NOW, adapter=StaticAdapter([car("A", 1970), car("A", 1971)])
    )
    assert result.seen == 1
    v = db.scalar(select(YardVehicle).where(YardVehicle.external_id == "A"))
    assert v is not None and v.year == 1971  # last occurrence wins


def test_same_stock_number_in_two_yards_is_two_vehicles(
    db: Session, make_yard: YardFactory
) -> None:
    a, b = make_yard(), make_yard()
    ingest_yard(db, a.id, now=NOW, adapter=StaticAdapter([car("001")]))
    ingest_yard(db, b.id, now=NOW, adapter=StaticAdapter([car("001")]))
    assert db.scalar(select(func.count()).where(YardVehicle.external_id == "001")) == 2


# --- safety guards -------------------------------------------------------------------


def test_empty_feed_does_not_wipe_the_yard(db: Session, make_yard: YardFactory) -> None:
    yard = make_yard()
    ingest_yard(db, yard.id, now=NOW, adapter=StaticAdapter([car("A"), car("B")]))
    result = ingest_yard(db, yard.id, now=NOW + timedelta(hours=1), adapter=StaticAdapter([]))

    assert result.status == "failed"
    assert result.error is not None and "empty feed" in result.error
    assert active(db, yard) == {"A", "B"}


def test_a_sudden_big_drop_is_refused(db: Session, make_yard: YardFactory) -> None:
    yard = make_yard()
    full = [car(f"S{i}") for i in range(40)]
    ingest_yard(db, yard.id, now=NOW, adapter=StaticAdapter(full))
    result = ingest_yard(
        db, yard.id, now=NOW + timedelta(hours=1), adapter=StaticAdapter(full[:10])
    )

    assert result.status == "failed" and result.error is not None and "below 50%" in result.error
    assert len(active(db, yard)) == 40


def test_a_normal_drop_is_applied(db: Session, make_yard: YardFactory) -> None:
    yard = make_yard()
    full = [car(f"S{i}") for i in range(40)]
    ingest_yard(db, yard.id, now=NOW, adapter=StaticAdapter(full))
    result = ingest_yard(db, yard.id, now=NOW + timedelta(days=1), adapter=StaticAdapter(full[:30]))
    assert (result.status, result.removed) == ("succeeded", 10)


def test_adapter_failure_is_recorded_and_changes_nothing(
    db: Session, make_yard: YardFactory
) -> None:
    yard = make_yard()
    ingest_yard(db, yard.id, now=NOW, adapter=StaticAdapter([car("A")]))
    result = ingest_yard(db, yard.id, now=NOW + timedelta(hours=1), adapter=FailingAdapter())

    assert result.status == "failed"
    run = db.get(IngestionRun, result.run_id)
    assert run is not None and run.status == "failed"
    assert run.error is not None and "503" in run.error
    assert active(db, yard) == {"A"}
    db.refresh(yard)
    assert yard.last_ingested_at == NOW  # unchanged by the failed run


def test_unknown_source_type_fails_cleanly(db: Session, make_yard: YardFactory) -> None:
    yard = make_yard()
    yard.source_type = "no-such-source"
    db.commit()
    result = ingest_yard(db, yard.id, now=NOW)
    assert result.status == "failed" and "UnknownSourceTypeError" in (result.error or "")


def test_a_yard_already_being_ingested_is_skipped(
    db: Session, engine: Engine, make_yard: YardFactory
) -> None:
    yard = make_yard()
    # Another worker holds this yard's lock on its own connection.
    with engine.connect() as other:
        other.execute(
            text("SELECT pg_advisory_lock(:ns, :id)"), {"ns": INGEST_LOCK_NAMESPACE, "id": yard.id}
        )
        try:
            result = ingest_yard(db, yard.id, now=NOW, adapter=StaticAdapter([car("A")]))
        finally:
            other.execute(
                text("SELECT pg_advisory_unlock(:ns, :id)"),
                {"ns": INGEST_LOCK_NAMESPACE, "id": yard.id},
            )
    assert result.status == "skipped"


# --- end to end with the fake adapter --------------------------------------------------


def test_fake_yard_over_a_week(db: Session, make_yard: YardFactory) -> None:
    """The real adapter through simulated time: DB state tracks the adapter exactly."""
    yard = make_yard(source_config={"seed": "week-test", "stock_prefix": "WK"})
    adapter = FakeYardAdapter(yard.source_config)

    first = ingest_yard(db, yard.id, now=NOW)
    assert first.status == "succeeded" and first.new == first.seen > 200

    for day in range(1, 8):
        when = NOW + timedelta(days=day)
        before = active(db, yard)
        result = ingest_yard(db, yard.id, now=when)
        expected = {v.external_id for v in adapter.fetch(when)}
        assert result.status == "succeeded"
        assert active(db, yard) == expected
        assert result.new == len(expected - before)
        assert result.removed == len(before - expected)


def test_missing_yard_raises(db: Session) -> None:
    with pytest.raises(ValueError, match="does not exist"):
        ingest_yard(db, 999_999, now=NOW)


# --- regression tests from the code review ---------------------------------------------


def test_reused_stock_number_for_a_different_car_is_a_new_arrival(
    db: Session, make_yard: YardFactory
) -> None:
    """Review finding: a recycled stock number used to silently become the new car."""
    yard = make_yard()
    first = ingest_yard(
        db, yard.id, now=NOW, adapter=StaticAdapter([car("A", 1970, "CHEVY", "CHEVELLE")])
    )
    later = NOW + timedelta(days=30)
    result = ingest_yard(
        db, yard.id, now=later, adapter=StaticAdapter([car("A", 2008, "FORD", "TAURUS")])
    )

    assert (result.new, result.removed) == (1, 1)
    old = db.get(YardVehicle, first.new_vehicle_ids[0])
    new = db.get(YardVehicle, result.new_vehicle_ids[0])
    assert old is not None and new is not None and old.id != new.id
    assert old.superseded_at == later and old.removed_at == later and old.year == 1970
    assert new.year == 2008 and new.first_seen_at == later and new.removed_at is None
    assert active(db, yard) == {"A"}


def test_respelling_the_same_car_is_not_a_new_arrival(db: Session, make_yard: YardFactory) -> None:
    yard = make_yard()
    ingest_yard(db, yard.id, now=NOW, adapter=StaticAdapter([car("A", 1970, "CHEVY", "CHEVELLE")]))
    result = ingest_yard(
        db, yard.id, now=NOW + timedelta(hours=1),
        adapter=StaticAdapter([car("A", 1970, "CHEVROLET", "Chevelle")]),
    )  # fmt: skip
    assert (result.new, result.removed) == (0, 0)


def test_departures_are_detected_despite_clock_skew(db: Session, make_yard: YardFactory) -> None:
    """Review finding: a run with an earlier clock than the previous run missed departures."""
    yard = make_yard()
    ingest_yard(
        db, yard.id, now=NOW + timedelta(seconds=5), adapter=StaticAdapter([car("A"), car("X")])
    )
    # Next run's container clock is 10 s behind the previous one's.
    result = ingest_yard(
        db, yard.id, now=NOW - timedelta(seconds=5), adapter=StaticAdapter([car("A")])
    )
    assert result.removed == 1
    assert active(db, yard) == {"A"}


def test_a_persistent_drop_is_accepted_after_consecutive_guard_failures(
    db: Session, make_yard: YardFactory
) -> None:
    """Review finding: a yard that really shrank used to fail ingestion forever."""
    yard = make_yard()
    full = [car(f"S{i}") for i in range(40)]
    ingest_yard(db, yard.id, now=NOW, adapter=StaticAdapter(full))

    shrunk = StaticAdapter(full[:10])
    for i in range(1, 4):  # INGEST_GUARD_CONFIRM_RUNS = 3
        r = ingest_yard(db, yard.id, now=NOW + timedelta(minutes=15 * i), adapter=shrunk)
        assert r.status == "failed"
    applied = ingest_yard(db, yard.id, now=NOW + timedelta(hours=1), adapter=shrunk)

    assert applied.status == "succeeded" and applied.removed == 30
    assert applied.warning is not None and "last 3 runs" in applied.warning
    assert len(active(db, yard)) == 10


def test_a_one_off_glitch_does_not_count_toward_confirmation(
    db: Session, make_yard: YardFactory
) -> None:
    yard = make_yard()
    full = [car(f"S{i}") for i in range(40)]
    shrunk = StaticAdapter(full[:10])
    ingest_yard(db, yard.id, now=NOW, adapter=StaticAdapter(full))
    ingest_yard(db, yard.id, now=NOW + timedelta(minutes=15), adapter=shrunk)  # guard
    ingest_yard(db, yard.id, now=NOW + timedelta(minutes=30), adapter=shrunk)  # guard
    ingest_yard(db, yard.id, now=NOW + timedelta(minutes=45), adapter=StaticAdapter(full))  # ok
    r = ingest_yard(db, yard.id, now=NOW + timedelta(hours=1), adapter=shrunk)
    assert r.status == "failed"  # the streak was broken, so the guard still holds


def test_force_overrides_the_guard(db: Session, make_yard: YardFactory) -> None:
    yard = make_yard()
    full = [car(f"S{i}") for i in range(40)]
    ingest_yard(db, yard.id, now=NOW, adapter=StaticAdapter(full))
    r = ingest_yard(
        db, yard.id, now=NOW + timedelta(hours=1), adapter=StaticAdapter(full[:5]), force=True
    )
    assert r.status == "succeeded" and r.removed == 35
    assert r.warning is not None and "force" in r.warning


def test_skipped_runs_are_recorded(db: Session, engine: Engine, make_yard: YardFactory) -> None:
    """Review finding: CLAUDE.md promised every attempt is recorded; skips weren't."""
    yard = make_yard()
    with engine.connect() as other:
        other.execute(
            text("SELECT pg_advisory_lock(:ns, :id)"), {"ns": INGEST_LOCK_NAMESPACE, "id": yard.id}
        )
        try:
            result = ingest_yard(db, yard.id, now=NOW, adapter=StaticAdapter([car("A")]))
        finally:
            other.execute(
                text("SELECT pg_advisory_unlock(:ns, :id)"),
                {"ns": INGEST_LOCK_NAMESPACE, "id": yard.id},
            )
    run = db.get(IngestionRun, result.run_id)
    assert run is not None and run.status == "skipped"
