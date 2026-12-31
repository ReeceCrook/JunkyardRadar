"""Ingest one yard's inventory: upsert what's there, mark what's gone.

The whole run happens in one transaction:

1. Take a per-yard advisory lock (`pg_try_advisory_xact_lock`). If another worker is
   already ingesting this yard, record a `skipped` run and stop. Transaction-scoped, so
   it's released on commit or rollback, even if the worker dies.
2. Fetch the complete inventory from the yard's adapter.
3. Safety guards: refuse an empty or suspiciously small feed rather than marking most of
   the yard as crushed because a source hiccuped. A drop that persists for several
   consecutive runs is accepted as real (or an operator can `force` it).
4. Resolve raw make/model/body text to catalog IDs.
5. Supersede reused stock numbers: if a stock number now describes a *different* car,
   retire the old row so the new car is inserted (and alerted on) as an arrival.
6. Upsert on (yard_id, external_id) among current rows, stamping each with this run's
   id. Postgres reports whether each row was inserted (`xmax = 0`), so we know exactly
   which cars are new.
7. Mark every active car this run didn't stamp as removed. Comparing run ids rather than
   timestamps means clock differences between containers can't hide a departure.

Re-running with the same feed changes nothing except last-seen markers: idempotent.
On failure the transaction rolls back and a `failed` IngestionRun is recorded separately.
"""

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import Boolean, case, func, literal_column, null, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session
from sqlalchemy.sql.dml import ReturningInsert

from app.core.config import get_settings
from app.models.yard import IngestionRun, Yard, YardVehicle
from app.services.vehicle_resolver import VehicleResolver, normalize_key
from app.sources.base import InventorySource, SourceVehicle
from app.sources.registry import build_adapter

logger = logging.getLogger(__name__)

# Namespace for pg advisory locks taken by ingestion: lock key = (namespace, yard_id).
INGEST_LOCK_NAMESPACE = 7301
UPSERT_CHUNK = 1000

Status = Literal["succeeded", "failed", "skipped"]

# Columns refreshed from the source on every run (never first_seen_at).
_REFRESHED_COLUMNS = (
    "year", "make_id", "model_id", "body_style_id", "raw_make", "raw_model", "raw_body",
    "raw_engine", "vin", "color", "row_label", "stall", "photo_url", "arrived_on",
    "last_seen_run_id",
)  # fmt: skip

# Columns that decide which wanted parts a car matches.
_MATCHED_COLUMNS = (
    YardVehicle.year,
    YardVehicle.make_id,
    YardVehicle.model_id,
    YardVehicle.body_style_id,
)


class IngestionGuardError(Exception):
    """The feed looks wrong (empty or a big drop); refuse to apply it."""


@dataclass
class IngestionResult:
    yard_id: int
    status: Status
    run_id: int | None = None
    seen: int = 0
    new: int = 0
    removed: int = 0
    unresolved: int = 0
    new_vehicle_ids: list[int] = field(default_factory=list)
    error: str | None = None
    #: Set when a guard tripped but the feed was applied anyway (forced or confirmed).
    warning: str | None = None


def ingest_yard(
    db: Session,
    yard_id: int,
    *,
    now: datetime | None = None,
    adapter: InventorySource | None = None,
    force: bool = False,
) -> IngestionResult:
    """Ingest one yard. Owns the transaction: it commits on success and rolls back on
    failure, so call it with a session that has no pending work of its own.

    `force=True` applies the feed even if a safety guard trips (operator override).
    """
    now = now or datetime.now(UTC)
    yard = db.get(Yard, yard_id)
    if yard is None:
        raise ValueError(f"yard {yard_id} does not exist")

    locked = db.scalar(
        text("SELECT pg_try_advisory_xact_lock(:ns, :id)"),
        {"ns": INGEST_LOCK_NAMESPACE, "id": yard_id},
    )
    if not locked:
        db.rollback()
        logger.info("yard %s: ingestion already running, skipping", yard_id)
        return _record_run(db, yard_id, now, "skipped", "another ingestion holds the lock")

    try:
        source = adapter or build_adapter(yard.source_type, yard.source_config)
        feed = _dedupe(source.fetch(now))
        warning = _check_guards(db, yard_id, len(feed), force=force)
        result = _apply(db, yard, feed, now)
        result.warning = warning
    except Exception as exc:
        db.rollback()
        logger.warning("yard %s: ingestion failed: %s", yard_id, exc)
        return _record_run(db, yard_id, now, "failed", f"{type(exc).__name__}: {exc}")

    db.commit()
    logger.info(
        "yard %s: seen=%d new=%d removed=%d unresolved=%d%s",
        yard_id, result.seen, result.new, result.removed, result.unresolved,
        f" (guard overridden: {warning})" if warning else "",
    )  # fmt: skip
    return result


def _dedupe(feed: list[SourceVehicle]) -> list[SourceVehicle]:
    """Sources occasionally repeat a stock number; the last occurrence wins."""
    return list({v.external_id: v for v in feed}.values())


def _check_guards(db: Session, yard_id: int, feed_size: int, *, force: bool) -> str | None:
    """Raise IngestionGuardError for a suspicious feed, unless overridden.

    Returns a warning string when a guard tripped but is being overridden, else None.
    """
    settings = get_settings()
    active = db.scalar(
        select(func.count())
        .select_from(YardVehicle)
        .where(YardVehicle.yard_id == yard_id, YardVehicle.removed_at.is_(None))
    )
    assert active is not None

    problem = None
    min_ratio = settings.ingest_guard_min_ratio
    if feed_size == 0 and active > 0:
        problem = f"empty feed but {active} vehicles active"
    elif active >= settings.ingest_guard_min_active and feed_size < active * min_ratio:
        problem = f"feed has {feed_size} vehicles but {active} are active (below {min_ratio:.0%})"

    if problem is None:
        return None
    if force:
        return f"{problem}; applied because force=True"
    confirm = settings.ingest_guard_confirm_runs
    if _previous_runs_were_guard_failures(db, yard_id, confirm):
        return f"{problem}; applied because the last {confirm} runs saw the same"
    raise IngestionGuardError(f"{problem}; refusing to apply")


def _previous_runs_were_guard_failures(db: Session, yard_id: int, n: int) -> bool:
    """True if the last `n` attempted (non-skipped) runs all failed on a guard.

    A glitchy source fails once and recovers; a yard that really shrank keeps reporting
    the smaller number. Once it has done so `n` times in a row, believe it.
    """
    errors = db.scalars(
        select(IngestionRun.error)
        .where(IngestionRun.yard_id == yard_id, IngestionRun.status != "skipped")
        .order_by(IngestionRun.started_at.desc(), IngestionRun.id.desc())
        .limit(n)
    ).all()
    return len(errors) == n and all(
        e is not None and e.startswith(IngestionGuardError.__name__) for e in errors
    )


def _same_car(old: Any, new: dict[str, Any]) -> bool:
    """Does an existing row and a new feed entry describe the same physical car?

    Compares resolved IDs when both sides resolved (so a source fixing "CHEVY" →
    "CHEVROLET" isn't a new car), otherwise the normalized raw text.
    """
    if old.year != new["year"]:
        return False
    if None not in (old.model_id, new["model_id"]):
        return bool((old.make_id, old.model_id) == (new["make_id"], new["model_id"]))
    return (normalize_key(old.raw_make), normalize_key(old.raw_model)) == (
        normalize_key(new["raw_make"]),
        normalize_key(new["raw_model"]),
    )


def _apply(db: Session, yard: Yard, feed: list[SourceVehicle], now: datetime) -> IngestionResult:
    run = IngestionRun(yard_id=yard.id, started_at=now, status="succeeded")
    db.add(run)
    db.flush()  # need run.id to stamp rows

    resolver = VehicleResolver.load(db)
    rows = []
    unresolved = 0
    for v in feed:
        res = resolver.resolve(raw_make=v.make, raw_model=v.model, year=v.year, raw_body=v.body)
        if not res.resolved:
            unresolved += 1
        rows.append(
            {
                "yard_id": yard.id,
                "external_id": v.external_id,
                "year": v.year,
                "make_id": res.make_id,
                "model_id": res.model_id,
                "body_style_id": res.body_style_id,
                "raw_make": v.make,
                "raw_model": v.model,
                "raw_body": v.body,
                "raw_engine": v.engine,
                "vin": v.vin,
                "color": v.color,
                "row_label": v.row,
                "stall": v.stall,
                "photo_url": v.photo_url,
                "arrived_on": v.arrived_on,
                "first_seen_at": now,
                "last_seen_at": now,
                "last_seen_run_id": run.id,
            }
        )

    # Step 5: retire rows whose stock number now belongs to a different car.
    current = {
        r.external_id: r
        for r in db.execute(
            select(
                YardVehicle.id, YardVehicle.external_id, YardVehicle.year, YardVehicle.make_id,
                YardVehicle.model_id, YardVehicle.raw_make, YardVehicle.raw_model,
                YardVehicle.removed_at,
            ).where(YardVehicle.yard_id == yard.id, YardVehicle.superseded_at.is_(None))
        )
    }  # fmt: skip
    replaced = [
        current[row["external_id"]]
        for row in rows
        if row["external_id"] in current and not _same_car(current[row["external_id"]], row)
    ]
    if replaced:
        db.execute(
            update(YardVehicle)
            .where(YardVehicle.id.in_([r.id for r in replaced]))
            .values(superseded_at=now, removed_at=func.coalesce(YardVehicle.removed_at, now))
        )
    replaced_active = sum(r.removed_at is None for r in replaced)

    # Step 6: upsert among current (non-superseded) rows.
    new_ids: list[int] = []
    for start in range(0, len(rows), UPSERT_CHUNK):
        stmt = pg_insert(YardVehicle).values(rows[start : start + UPSERT_CHUNK])
        ex = stmt.excluded
        upsert: ReturningInsert[int, bool] = stmt.on_conflict_do_update(
            index_elements=[YardVehicle.yard_id, YardVehicle.external_id],
            index_where=YardVehicle.superseded_at.is_(None),
            set_={
                **{col: ex[col] for col in _REFRESHED_COLUMNS},
                "last_seen_at": func.greatest(YardVehicle.last_seen_at, ex.last_seen_at),
                # A car that reappears (a source glitch) is active again, not new.
                "removed_at": None,
                # Match it again if it now reads as a different vehicle, or was away (parts
                # added meanwhile haven't seen it). Users already alerted aren't alerted again.
                "matched_at": case(
                    (
                        or_(
                            YardVehicle.removed_at.is_not(None),
                            *(col.is_distinct_from(ex[col.key]) for col in _MATCHED_COLUMNS),
                        ),
                        null(),
                    ),
                    else_=YardVehicle.matched_at,
                ),
            },
        ).returning(YardVehicle.id, literal_column("xmax = 0", Boolean).label("inserted"))
        new_ids.extend(row.id for row in db.execute(upsert) if row.inserted)

    # Step 7: anything active that this run didn't stamp has left the yard.
    removed = db.execute(
        update(YardVehicle)
        .where(
            YardVehicle.yard_id == yard.id,
            YardVehicle.removed_at.is_(None),
            YardVehicle.last_seen_run_id.is_distinct_from(run.id),
        )
        .values(removed_at=now)
        .returning(YardVehicle.id)
    ).all()

    yard.last_ingested_at = now
    run.finished_at = datetime.now(UTC)
    run.seen_count = len(feed)
    run.new_count = len(new_ids)
    run.removed_count = len(removed) + replaced_active
    run.unresolved_count = unresolved
    return IngestionResult(
        yard_id=yard.id,
        status="succeeded",
        run_id=run.id,
        seen=run.seen_count,
        new=run.new_count,
        removed=run.removed_count,
        unresolved=unresolved,
        new_vehicle_ids=new_ids,
    )


def _record_run(
    db: Session, yard_id: int, now: datetime, status: Status, error: str
) -> IngestionResult:
    """Record a run that didn't apply anything (failed or skipped), in its own commit."""
    run = IngestionRun(
        yard_id=yard_id,
        started_at=now,
        finished_at=datetime.now(UTC),
        status=status,
        error=error[:2000],
    )
    db.add(run)
    db.commit()
    return IngestionResult(yard_id=yard_id, status=status, run_id=run.id, error=run.error)
