"""Match cars in yards against wanted parts and record notifications.

Work is found through database markers, never handed over in memory, so anything
interrupted is picked up by the next sweep:

- `yard_vehicles.matched_at IS NULL`: a car nobody's list has been checked against.
- `wanted_parts.matched_at IS NULL`: a new or edited part (or its owner moved), to be
  checked against the cars already in the yards.

A car arriving while a part is being added can't slip between the two. Both are committed
before they're matched, so whichever is matched second sees the other.

Each batch locks its rows, records matches and sets the markers in one transaction. Edits
clear the marker with a SQL UPDATE (`request_rematch`), which waits for that lock, so a
batch working from old criteria can't overwrite the request.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import (
    ColumnElement,
    Function,
    Integer,
    Null,
    and_,
    case,
    cast,
    delete,
    exists,
    func,
    null,
    or_,
    select,
    true,
    union_all,
    update,
)
from sqlalchemy.dialects.postgresql import ARRAY, aggregate_order_by
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.catalog import ModelGeneration
from app.models.interchange import InterchangePart, PartFitment
from app.models.notification import Notification, NotificationMatch
from app.models.user import User
from app.models.wanted import WantedPart, WantedPartCriterion
from app.models.yard import Yard, YardVehicle

logger = logging.getLogger(__name__)

VEHICLE_BATCH = 500
PART_BATCH = 200
# Users who must say a shared fitment is wrong (and outnumber those who confirm it).
DISPUTES_TO_STOP = 2


@dataclass
class MatchingResult:
    vehicles: int = 0
    parts: int = 0
    notifications: int = 0


def match_pending(db: Session) -> MatchingResult:
    """Match everything outstanding. Commits after every batch."""
    result = MatchingResult()
    while ids := _lock_vehicles(db):
        result.notifications += _record_matches(db, YardVehicle.id.in_(ids))
        db.execute(
            update(YardVehicle)
            .where(YardVehicle.id.in_(ids))
            .values(matched_at=func.now())
            .execution_options(synchronize_session=False)
        )
        db.commit()
        result.vehicles += len(ids)
    while batch := _match_part_batch(db):
        result.parts += batch.parts
        result.notifications += batch.notifications
    db.rollback()  # end the transaction the last, empty lookup opened
    if result.vehicles or result.parts:
        logger.info(
            "matched %d vehicles and %d parts: %d new notifications",
            result.vehicles, result.parts, result.notifications,
        )  # fmt: skip
    return result


def match_user_parts_now(db: Session, user_id: int) -> None:
    """Match a user's outstanding parts straight after they saved a change.

    The change is already committed, so a failure here mustn't look like a failed save:
    the marker is still set and the next sweep retries.
    """
    try:
        while _match_part_batch(db, user_id=user_id):
            pass
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception("matching for user %s failed; the next sweep will retry", user_id)


def request_rematch(db: Session, which: ColumnElement[bool]) -> None:
    """Mark wanted parts as needing matching. The caller commits.

    Always a SQL UPDATE: assigning None on a loaded object is a no-op if it was loaded
    as None, and would miss a batch that set the marker in the meantime.
    """
    _set_part_marker(db, which, null())


def _set_part_marker(
    db: Session, which: ColumnElement[bool], value: Null | Function[datetime]
) -> None:
    db.execute(
        update(WantedPart)
        .where(which)
        # Not an edit by the user, so leave updated_at alone (it has an onupdate).
        .values(matched_at=value, updated_at=WantedPart.updated_at)
        .execution_options(synchronize_session=False)
    )


def _lock_vehicles(db: Session) -> Sequence[int]:
    return db.scalars(
        select(YardVehicle.id)
        .join(Yard, Yard.id == YardVehicle.yard_id)
        .where(YardVehicle.matched_at.is_(None), YardVehicle.removed_at.is_(None), Yard.is_active)
        .order_by(YardVehicle.id)
        .limit(VEHICLE_BATCH)
        .with_for_update(of=YardVehicle, skip_locked=True)
    ).all()


def _match_part_batch(db: Session, user_id: int | None = None) -> MatchingResult | None:
    """Match one batch of outstanding parts and commit. None when there are none."""
    pending = [WantedPart.matched_at.is_(None), WantedPart.is_active]
    if user_id is not None:
        pending.append(WantedPart.user_id == user_id)
    ids = db.scalars(
        select(WantedPart.id)
        .where(*pending)
        .order_by(WantedPart.id)
        .limit(PART_BATCH)
        .with_for_update(skip_locked=True)
    ).all()
    if not ids:
        return None
    # An edited part (or one whose owner moved) may no longer match cars it used to, so
    # rebuild its reasons. The notification rows stay, which is what prevents a second email.
    # Cars that have left can't be matched again, so theirs are kept as history.
    db.execute(
        delete(NotificationMatch)
        .where(
            NotificationMatch.wanted_part_id.in_(ids),
            NotificationMatch.notification_id == Notification.id,
            Notification.yard_vehicle_id == YardVehicle.id,
            YardVehicle.removed_at.is_(None),
        )
        .execution_options(synchronize_session=False)
    )
    created = _record_matches(db, WantedPart.id.in_(ids))
    _set_part_marker(db, WantedPart.id.in_(ids), func.now())
    db.commit()
    return MatchingResult(parts=len(ids), notifications=created)


def _body_fits(body_style_id: ColumnElement[int | None]) -> ColumnElement[bool]:
    # A listing that doesn't say still matches, flagged as unconfirmed below.
    seen = YardVehicle.body_style_id
    return or_(body_style_id.is_(None), seen.is_(None), body_style_id == seen)


def _criterion_fits_vehicle() -> ColumnElement[bool]:
    c, v = WantedPartCriterion, YardVehicle
    built_on_platform = exists().where(
        ModelGeneration.model_id == v.model_id,
        ModelGeneration.platform_id == c.platform_id,
        ModelGeneration.year_start <= v.year,
        or_(ModelGeneration.year_end.is_(None), ModelGeneration.year_end >= v.year),
    )
    return and_(
        c.wanted_part_id == WantedPart.id,
        v.year.between(c.year_start, c.year_end),
        or_(
            and_(c.platform_id.is_not(None), built_on_platform),
            and_(
                c.make_id == v.make_id,
                or_(c.model_id.is_(None), c.model_id == v.model_id),
            ),
        ),
        _body_fits(c.body_style_id.expression),
    )


def _fitment_fits_vehicle() -> ColumnElement[bool]:
    f, p, v = PartFitment, InterchangePart, YardVehicle
    return and_(
        f.interchange_part_id == WantedPart.interchange_part_id,
        f.retired_at.is_(None),
        # Checked here too, because an owner can stop sharing a part others have linked to.
        exists().where(
            p.id == f.interchange_part_id,
            p.retired_at.is_(None),
            or_(
                p.owner_id.is_(None),
                p.owner_id == WantedPart.user_id,
                # Enough people said it's wrong: stop sending others to look at it.
                and_(
                    p.is_public,
                    or_(
                        f.dispute_count < DISPUTES_TO_STOP,
                        f.dispute_count <= f.confirm_count,
                    ),
                ),
            ),
        ),
        f.model_id == v.model_id,
        v.year.between(f.year_start, f.year_end),
        _body_fits(f.body_style_id.expression),
    )


def _record_matches(db: Session, scope: ColumnElement[bool]) -> int:
    """Insert notifications (and the parts behind them) for all matches within `scope`.

    A car matches a part if the user listed it, or if the part's interchange fitments do.
    Returns how many notifications are new.
    """
    c, f, v = WantedPartCriterion, PartFitment, YardVehicle
    eligible = (
        scope,
        WantedPart.is_active,
        v.removed_at.is_(None),
        Yard.is_active,
        # NULL (so no match) until the user has set a home location.
        func.ST_DWithin(Yard.location, User.home_location, User.search_radius_m),
    )
    # Yard engine text isn't resolved to catalog engines yet, so an engine is never confirmed.
    by_criterion = (
        select(
            WantedPart.user_id.label("user_id"),
            WantedPart.id.label("part_id"),
            v.id.label("vehicle_id"),
            or_(
                c.engine_id.is_not(None),
                and_(c.body_style_id.is_not(None), v.body_style_id.is_(None)),
            ).label("unconfirmed"),
            cast(null(), Integer).label("fitment_id"),
            cast(null(), Integer).label("source_rank"),
        )
        .select_from(WantedPart)
        .join(User, User.id == WantedPart.user_id)
        .join(v, true())
        .join(c, _criterion_fits_vehicle())
        .join(Yard, Yard.id == v.yard_id)
        .where(*eligible)
    )
    by_fitment = (
        select(
            WantedPart.user_id,
            WantedPart.id,
            v.id,
            and_(f.body_style_id.is_not(None), v.body_style_id.is_(None)),
            f.id,
            case({"factory_book": 1, "first_hand": 2}, value=f.source_kind, else_=3),
        )
        .select_from(WantedPart)
        .join(User, User.id == WantedPart.user_id)
        .join(v, true())
        .join(f, _fitment_fits_vehicle())
        .join(Yard, Yard.id == v.yard_id)
        .where(*eligible)
    )
    hits = union_all(by_criterion, by_fitment).subquery()
    # Several can fit the same car. The surest fitment is the one worth showing.
    best_fitment = func.array_agg(
        aggregate_order_by(
            hits.c.fitment_id, hits.c.source_rank, hits.c.unconfirmed, hits.c.fitment_id
        ),
        type_=ARRAY(Integer),
    ).filter(hits.c.fitment_id.is_not(None))
    found = (
        select(
            hits.c.user_id,
            hits.c.part_id,
            hits.c.vehicle_id,
            # One sure fit is enough.
            func.bool_and(hits.c.unconfirmed).label("unconfirmed"),
            func.bool_or(hits.c.fitment_id.is_(None)).label("listed"),
            best_fitment[1].label("fitment_id"),
        )
        .group_by(hits.c.user_id, hits.c.part_id, hits.c.vehicle_id)
        .subquery()
    )
    created = db.scalars(
        pg_insert(Notification)
        .from_select(
            ["user_id", "yard_vehicle_id"],
            select(found.c.user_id, found.c.vehicle_id)
            .distinct()
            # The same order everywhere, so concurrent batches can't deadlock.
            .order_by(found.c.user_id, found.c.vehicle_id),
        )
        .on_conflict_do_nothing(index_elements=["user_id", "yard_vehicle_id"])
        .returning(Notification.id)
    ).all()
    reasons = pg_insert(NotificationMatch).from_select(
        ["notification_id", "wanted_part_id", "unconfirmed", "listed", "fitment_id"],
        select(
            Notification.id,
            found.c.part_id,
            found.c.unconfirmed,
            found.c.listed,
            found.c.fitment_id,
        )
        .join(
            found,
            and_(
                found.c.user_id == Notification.user_id,
                found.c.vehicle_id == Notification.yard_vehicle_id,
            ),
        )
        .order_by(Notification.id, found.c.part_id),
    )
    db.execute(
        reasons.on_conflict_do_update(
            index_elements=["notification_id", "wanted_part_id"],
            set_={k: reasons.excluded[k] for k in ("unconfirmed", "listed", "fitment_id")},
        )
    )
    return len(created)
