"""Read-side queries for yards and their inventory."""

from collections.abc import Sequence
from dataclasses import dataclass

from geoalchemy2 import WKBElement, WKTElement
from sqlalchemy import Float, Select, cast, func, null, select
from sqlalchemy.orm import Session, joinedload

from app.models.yard import Yard, YardVehicle


@dataclass(frozen=True)
class YardWithStats:
    yard: Yard
    distance_m: float | None
    active_vehicle_count: int


def _active_count_subquery() -> Select[int, int]:
    return (
        select(YardVehicle.yard_id, func.count().label("n"))
        .where(YardVehicle.removed_at.is_(None))
        .group_by(YardVehicle.yard_id)
    )


def yards_near(
    db: Session, origin: WKBElement | WKTElement, radius_m: float
) -> list[YardWithStats]:
    """Active yards within `radius_m` of `origin`, nearest first.

    ST_DWithin on geography uses the GiST index on yards.location; ST_Distance is then
    only computed for the yards that passed.
    """
    counts = _active_count_subquery().subquery()
    distance = func.ST_Distance(Yard.location, origin).label("distance_m")
    rows = db.execute(
        select(Yard, distance, func.coalesce(counts.c.n, 0))
        .outerjoin(counts, counts.c.yard_id == Yard.id)
        .where(Yard.is_active, func.ST_DWithin(Yard.location, origin, radius_m))
        .order_by(distance)
    ).all()
    return [YardWithStats(y, float(d), int(n)) for y, d, n in rows]


def get_yard(
    db: Session, slug: str, origin: WKBElement | WKTElement | None
) -> YardWithStats | None:
    distance = (
        func.ST_Distance(Yard.location, origin)
        if origin is not None
        else cast(null(), Float)  # typed NULL; an untyped one comes back as text
    )
    active = (
        select(func.count())
        .where(YardVehicle.yard_id == Yard.id, YardVehicle.removed_at.is_(None))
        .scalar_subquery()
    )
    # Inactive yards aren't ingested, so their inventory is stale: don't serve them.
    row = db.execute(
        select(Yard, active, distance).where(Yard.slug == slug, Yard.is_active)
    ).first()
    if row is None:
        return None
    yard, n, dist = row
    return YardWithStats(yard, float(dist) if dist is not None else None, int(n))


@dataclass(frozen=True)
class VehicleFilters:
    make_id: int | None = None
    model_id: int | None = None
    year_min: int | None = None
    year_max: int | None = None
    include_removed: bool = False


def list_vehicles(
    db: Session, yard_id: int, filters: VehicleFilters, *, limit: int, offset: int
) -> tuple[Sequence[YardVehicle], int]:
    conds = [YardVehicle.yard_id == yard_id]
    if not filters.include_removed:
        conds.append(YardVehicle.removed_at.is_(None))
    if filters.make_id is not None:
        conds.append(YardVehicle.make_id == filters.make_id)
    if filters.model_id is not None:
        conds.append(YardVehicle.model_id == filters.model_id)
    if filters.year_min is not None:
        conds.append(YardVehicle.year >= filters.year_min)
    if filters.year_max is not None:
        conds.append(YardVehicle.year <= filters.year_max)

    total = db.scalar(select(func.count()).select_from(YardVehicle).where(*conds)) or 0
    items = db.scalars(
        select(YardVehicle)
        .where(*conds)
        .options(
            joinedload(YardVehicle.make),
            joinedload(YardVehicle.model),
            joinedload(YardVehicle.body_style),
        )
        # Newest arrivals first; id breaks ties so pages are stable.
        .order_by(YardVehicle.first_seen_at.desc(), YardVehicle.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return items, total
