"""Read side of matching: the cars in yards now (or once) that suit a user's active parts."""

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import ColumnElement, Date, Float, and_, cast, func, null, select, update
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.interchange import PartFitment
from app.models.notification import Notification, NotificationMatch
from app.models.user import User
from app.models.wanted import WantedPart
from app.models.yard import Yard, YardVehicle


@dataclass(frozen=True)
class MatchFilters:
    wanted_part_id: int | None = None
    yard_slug: str | None = None
    include_departed: bool = False


@dataclass(frozen=True)
class MatchWithDistance:
    notification: Notification
    distance_m: float | None


@dataclass(frozen=True)
class YardMatchCount:
    yard_id: int
    count: int
    unseen: int


def _conditions(user: User, filters: MatchFilters) -> list[ColumnElement[bool]]:
    """For queries over Notification joined to YardVehicle and Yard."""
    wanted = NotificationMatch.wanted_part.has(WantedPart.is_active)
    if filters.wanted_part_id is not None:
        wanted = and_(wanted, NotificationMatch.wanted_part_id == filters.wanted_part_id)
    conds: list[ColumnElement[bool]] = [
        Notification.user_id == user.id,
        Yard.is_active.is_(True),
        Notification.matches.any(wanted),
    ]
    if filters.yard_slug is not None:
        conds.append(Yard.slug == filters.yard_slug)
    if not filters.include_departed:
        conds.append(YardVehicle.removed_at.is_(None))
    return conds


def list_matches(
    db: Session, user: User, filters: MatchFilters, *, limit: int, offset: int
) -> tuple[list[MatchWithDistance], int]:
    """Newest arrivals first, with the total for paging."""
    conds = _conditions(user, filters)
    total = db.scalar(
        select(func.count())
        .select_from(Notification)
        .join(Notification.yard_vehicle)
        .join(YardVehicle.yard)
        .where(*conds)
    )
    distance = (
        func.ST_Distance(Yard.location, user.home_location)
        if user.home_location is not None
        else cast(null(), Float)
    )
    # The date shown to the user: the yard's own, or else the day we first saw the car.
    arrived = func.coalesce(YardVehicle.arrived_on, cast(YardVehicle.first_seen_at, Date))
    rows = db.execute(
        select(Notification, distance)
        .join(Notification.yard_vehicle)
        .join(YardVehicle.yard)
        .where(*conds)
        .options(
            joinedload(Notification.yard_vehicle).options(
                joinedload(YardVehicle.yard),
                joinedload(YardVehicle.make),
                joinedload(YardVehicle.model),
                joinedload(YardVehicle.body_style),
            ),
            selectinload(Notification.matches).options(
                joinedload(NotificationMatch.wanted_part),
                joinedload(NotificationMatch.fitment).joinedload(PartFitment.interchange_part),
            ),
        )
        .order_by(arrived.desc(), YardVehicle.first_seen_at.desc(), Notification.id.desc())
        .limit(limit)
        .offset(offset)
        # Matching writes these rows with bulk SQL, so don't trust what the session holds.
        .execution_options(populate_existing=True)
    ).all()
    return [MatchWithDistance(n, float(d) if d is not None else None) for n, d in rows], total or 0


def count_by_yard(db: Session, user: User) -> list[YardMatchCount]:
    """How many matching cars are in each yard right now. Yards without any are left out."""
    rows = db.execute(
        select(Yard.id, func.count(), func.count().filter(Notification.seen_at.is_(None)))
        .select_from(Notification)
        .join(Notification.yard_vehicle)
        .join(YardVehicle.yard)
        .where(*_conditions(user, MatchFilters()))
        .group_by(Yard.id)
        .order_by(Yard.id)
    ).all()
    return [YardMatchCount(yard_id, n, unseen) for yard_id, n, unseen in rows]


def mark_seen(db: Session, user: User, ids: Sequence[int]) -> None:
    """The user has these cars on screen. Ids that aren't theirs are ignored."""
    db.execute(
        update(Notification)
        .where(
            Notification.id.in_(ids),
            Notification.user_id == user.id,
            Notification.seen_at.is_(None),
        )
        .values(seen_at=func.now())
        .execution_options(synchronize_session=False)
    )
    db.commit()
