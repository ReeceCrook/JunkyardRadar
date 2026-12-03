"""Ingest one yard's inventory: upsert what's there, mark what's gone.

The whole run happens in one transaction:

1. Take a per-yard advisory lock (`pg_try_advisory_xact_lock`). If another worker is
   already ingesting this yard, skip. Transaction-scoped, so it's released on commit or
   rollback, even if the worker dies.
2. Fetch the complete inventory from the yard's adapter.
3. Safety guards: refuse an empty or suspiciously small feed rather than marking most of
   the yard as crushed because a source hiccuped.
4. Resolve raw make/model/body text to catalog IDs.
5. Upsert on (yard_id, external_id). Postgres reports whether each row was inserted or
   updated (`xmax = 0` means inserted), so we know exactly which cars are new.
6. Mark every still-active car we didn't see in this run as removed.

Re-running with the same feed changes nothing except `last_seen_at`: idempotent.
On failure the transaction rolls back and a `failed` IngestionRun is recorded separately.
"""

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import Boolean, func, literal_column, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session
from sqlalchemy.sql.dml import ReturningInsert

from app.core.config import get_settings
from app.models.yard import IngestionRun, Yard, YardVehicle
from app.services.vehicle_resolver import VehicleResolver
from app.sources.base import InventorySource, SourceVehicle
from app.sources.registry import build_adapter

logger = logging.getLogger(__name__)

# Namespace for pg advisory locks taken by ingestion: lock key = (namespace, yard_id).
INGEST_LOCK_NAMESPACE = 7301
UPSERT_CHUNK = 1000

Status = Literal["succeeded", "failed", "skipped"]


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


def ingest_yard(
    db: Session,
    yard_id: int,
    *,
    now: datetime | None = None,
    adapter: InventorySource | None = None,
) -> IngestionResult:
    """Ingest one yard. Owns the transaction: it commits on success and rolls back on
    failure, so call it with a session that has no pending work of its own."""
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
        return IngestionResult(yard_id=yard_id, status="skipped")

    try:
        source = adapter or build_adapter(yard.source_type, yard.source_config)
        feed = _dedupe(source.fetch(now))
        _check_guards(db, yard_id, len(feed))
        result = _apply(db, yard, feed, now)
    except Exception as exc:
        db.rollback()
        logger.warning("yard %s: ingestion failed: %s", yard_id, exc)
        return _record_failure(db, yard_id, now, exc)

    db.commit()
    logger.info(
        "yard %s: seen=%d new=%d removed=%d unresolved=%d",
        yard_id, result.seen, result.new, result.removed, result.unresolved,
    )  # fmt: skip
    return result


def _dedupe(feed: list[SourceVehicle]) -> list[SourceVehicle]:
    """Sources occasionally repeat a stock number; the last occurrence wins."""
    return list({v.external_id: v for v in feed}.values())


def _check_guards(db: Session, yard_id: int, feed_size: int) -> None:
    settings = get_settings()
    active = db.scalar(
        select(func.count())
        .select_from(YardVehicle)
        .where(YardVehicle.yard_id == yard_id, YardVehicle.removed_at.is_(None))
    )
    assert active is not None
    if feed_size == 0 and active > 0:
        raise IngestionGuardError(
            f"empty feed but {active} vehicles active; refusing to remove all"
        )
    min_ratio = settings.ingest_guard_min_ratio
    if active >= settings.ingest_guard_min_active and feed_size < active * min_ratio:
        raise IngestionGuardError(
            f"feed has {feed_size} vehicles but {active} are active "
            f"(below {min_ratio:.0%}); refusing to apply"
        )


def _apply(db: Session, yard: Yard, feed: list[SourceVehicle], now: datetime) -> IngestionResult:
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
            }
        )

    new_ids: list[int] = []
    for start in range(0, len(rows), UPSERT_CHUNK):
        stmt = pg_insert(YardVehicle).values(rows[start : start + UPSERT_CHUNK])
        ex = stmt.excluded
        upsert: ReturningInsert[int, bool] = stmt.on_conflict_do_update(
            index_elements=[YardVehicle.yard_id, YardVehicle.external_id],
            set_={
                # Refresh everything the source may have corrected, but never first_seen_at.
                **{
                    col: ex[col]
                    for col in (
                        "year",
                        "make_id",
                        "model_id",
                        "body_style_id",
                        "raw_make",
                        "raw_model",
                        "raw_body",
                        "raw_engine",
                        "vin",
                        "color",
                        "row_label",
                        "stall",
                        "photo_url",
                        "arrived_on",
                    )
                },
                # Never move backwards in time if runs ever overlap.
                "last_seen_at": func.greatest(YardVehicle.last_seen_at, ex.last_seen_at),
                # A car that reappears (a source glitch) is active again.
                "removed_at": None,
            },
        ).returning(YardVehicle.id, literal_column("xmax = 0", Boolean).label("inserted"))
        new_ids.extend(row.id for row in db.execute(upsert) if row.inserted)

    removed = db.execute(
        update(YardVehicle)
        .where(
            YardVehicle.yard_id == yard.id,
            YardVehicle.removed_at.is_(None),
            YardVehicle.last_seen_at < now,
        )
        .values(removed_at=now)
        .returning(YardVehicle.id)
    ).all()

    yard.last_ingested_at = now
    run = IngestionRun(
        yard_id=yard.id,
        started_at=now,
        finished_at=datetime.now(UTC),
        status="succeeded",
        seen_count=len(feed),
        new_count=len(new_ids),
        removed_count=len(removed),
        unresolved_count=unresolved,
    )
    db.add(run)
    db.flush()
    return IngestionResult(
        yard_id=yard.id,
        status="succeeded",
        run_id=run.id,
        seen=len(feed),
        new=len(new_ids),
        removed=len(removed),
        unresolved=unresolved,
        new_vehicle_ids=new_ids,
    )


def _record_failure(db: Session, yard_id: int, now: datetime, exc: Exception) -> IngestionResult:
    run = IngestionRun(
        yard_id=yard_id,
        started_at=now,
        finished_at=datetime.now(UTC),
        status="failed",
        error=f"{type(exc).__name__}: {exc}"[:2000],
    )
    db.add(run)
    db.commit()
    return IngestionResult(yard_id=yard_id, status="failed", run_id=run.id, error=run.error)
