"""Interchange parts: who can see and change them, votes, and validation.

Everyone sees the shared library. The parts a user enters are theirs alone unless they share
them, and a stranger's claim counts for little until others confirm it. Changing a part's
fitments rechecks every wanted part linked to it.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import ColumnElement, and_, delete, func, insert, or_, select, update
from sqlalchemy.orm import Session, selectinload

from app.models.interchange import FitmentVote, InterchangePart, PartFitment
from app.models.user import User
from app.models.wanted import WantedPart
from app.services import matching
from app.services.catalog import CatalogIndex
from app.services.vehicles import VehicleSpec, validate_vehicles

MAX_FITMENTS = 100
MAX_INTERCHANGE_PARTS_PER_USER = 200

SourceKind = Literal["factory_book", "first_hand", "secondhand"]
Confidence = Literal["high", "medium", "low", "confirmed", "disputed", "sample"]

# How sure we are follows from the kind of source, so nobody has to rate their own claim.
CONFIDENCE: dict[str, Confidence] = {
    "factory_book": "high",  # the maker's own parts book lists the same part number
    "first_hand": "medium",  # someone has swapped it, or compared the two
    "secondhand": "low",  # an article, a forum post, word of mouth
}


class InterchangePartNotFoundError(Exception):
    pass


class InterchangePartReadOnlyError(Exception):
    pass


class InterchangePartInUseError(Exception):
    pass


class InterchangeValidationError(Exception):
    pass


@dataclass(frozen=True)
class FitmentInput:
    make_id: int
    model_id: int
    year_start: int
    year_end: int
    source_kind: SourceKind
    source: str
    body_style_id: int | None = None
    source_url: str | None = None
    check_note: str | None = None

    def vehicle(self) -> VehicleSpec:
        return VehicleSpec(
            self.year_start, self.year_end,
            make_id=self.make_id, model_id=self.model_id, body_style_id=self.body_style_id,
        )  # fmt: skip


# Users, besides the owner, who must agree before a shared fitment counts as confirmed.
VOTES_NEEDED = 2


def confidence(part: InterchangePart, fitment: PartFitment, viewer_id: int) -> Confidence:
    if part.is_sample:
        return "sample"
    if fitment.dispute_count and fitment.dispute_count >= fitment.confirm_count:
        return "disputed"
    if part.owner_id is not None and part.owner_id != viewer_id:
        # Whatever source a stranger names, nobody has checked it.
        return "confirmed" if fitment.confirm_count >= VOTES_NEEDED else "low"
    return CONFIDENCE[fitment.source_kind]


def link_for(part: InterchangePart, fitment: PartFitment, viewer_id: int) -> str | None:
    """The source's link, but never one a stranger supplied: it could go anywhere."""
    return fitment.source_url if part.owner_id in (None, viewer_id) else None


def is_visible_to(part: InterchangePart, viewer_id: int) -> bool:
    return part.retired_at is None and (part.owner_id in (None, viewer_id) or part.is_public)


def visible_to(user_id: int | ColumnElement[int]) -> ColumnElement[bool]:
    p = InterchangePart
    return and_(
        p.retired_at.is_(None), or_(p.owner_id == user_id, p.owner_id.is_(None), p.is_public)
    )


def list_visible(db: Session, user: User) -> Sequence[InterchangePart]:
    return db.scalars(
        select(InterchangePart)
        .where(
            visible_to(user.id),
        )
        .options(selectinload(InterchangePart.fitments))
        .order_by(
            InterchangePart.owner_id.is_distinct_from(user.id),  # their own first
            func.lower(InterchangePart.name),
            InterchangePart.id,
        )
        .execution_options(populate_existing=True)
    ).all()


def get_visible(db: Session, user: User, part_id: int) -> InterchangePart:
    part = db.scalar(
        select(InterchangePart)
        .where(
            InterchangePart.id == part_id,
            # Another user's private part is "not found", so its existence isn't given away.
            visible_to(user.id),
        )
        .options(selectinload(InterchangePart.fitments))
        .execution_options(populate_existing=True)
    )
    if part is None:
        raise InterchangePartNotFoundError(part_id)
    return part


def _get_own_locked(db: Session, user: User, part_id: int) -> InterchangePart:
    """The lock waits for (and holds off) anyone linking a wanted part to this one, so a new
    link can neither miss the recheck after an edit nor point at a deleted part."""
    part = get_visible(db, user, part_id)
    if part.owner_id != user.id:
        raise InterchangePartReadOnlyError(part_id)
    db.execute(
        select(InterchangePart.id).where(InterchangePart.id == part_id).with_for_update()
    ).one()
    db.refresh(part)
    if part.retired_at is not None:
        raise InterchangePartNotFoundError(part_id)
    return part


def _validate(idx: CatalogIndex, fitments: Sequence[FitmentInput]) -> None:
    if not 1 <= len(fitments) <= MAX_FITMENTS:
        raise InterchangeValidationError(f"A part needs between 1 and {MAX_FITMENTS} vehicles")
    validate_vehicles(idx, [f.vehicle() for f in fitments], InterchangeValidationError)


def create_part(
    db: Session,
    user: User,
    idx: CatalogIndex,
    *,
    name: str,
    part_number: str | None,
    casting_numbers: str | None = None,
    notes: str | None,
    fitments: Sequence[FitmentInput],
    is_public: bool = False,
) -> InterchangePart:
    count = db.scalar(
        select(func.count()).where(
            InterchangePart.owner_id == user.id, InterchangePart.retired_at.is_(None)
        )
    )
    if (count or 0) >= MAX_INTERCHANGE_PARTS_PER_USER:
        raise InterchangeValidationError(
            f"You can add up to {MAX_INTERCHANGE_PARTS_PER_USER} parts to the library"
        )
    _validate(idx, fitments)
    part = InterchangePart(
        owner_id=user.id, name=name, part_number=part_number, casting_numbers=casting_numbers,
        notes=notes, is_public=is_public,
    )  # fmt: skip
    db.add(part)
    db.flush()
    replace_fitments(db, part, fitments)
    db.commit()
    return get_visible(db, user, part.id)


def replace_part(
    db: Session,
    user: User,
    idx: CatalogIndex,
    part_id: int,
    *,
    name: str,
    part_number: str | None,
    casting_numbers: str | None = None,
    notes: str | None,
    fitments: Sequence[FitmentInput],
    is_public: bool = False,
) -> InterchangePart:
    part = _get_own_locked(db, user, part_id)
    _validate(idx, fitments)
    # People confirmed that these vehicles carry *this* part, so a new name or number is a new
    # claim and starts again without votes.
    same_part = (part.name, part.part_number, part.casting_numbers) == (
        name, part_number, casting_numbers,
    )  # fmt: skip
    part.name, part.part_number, part.notes = name, part_number, notes
    part.casting_numbers = casting_numbers
    changed = replace_fitments(db, part, fitments, keep_unchanged=same_part)
    if part.is_public != is_public:
        part.is_public = is_public
        db.flush()
        matching.request_rematch(db, WantedPart.interchange_part_id == part.id)
    db.commit()
    if changed:
        matching.match_user_parts_now(db, user.id)
    return get_visible(db, user, part_id)


def delete_part(db: Session, user: User, part_id: int) -> None:
    part = _get_own_locked(db, user, part_id)
    using = db.scalars(
        select(WantedPart.name)
        # Only their own: other people's lists are private, and theirs just lose this part.
        .where(WantedPart.interchange_part_id == part_id, WantedPart.user_id == user.id)
        .order_by(WantedPart.name)
    ).all()
    if using:
        # Unlinking for them could leave a wanted part that matches nothing.
        raise InterchangePartInUseError(
            f"Still used on your wanted list by: {', '.join(using)}. Change that first."
        )
    part.retired_at = func.now()
    db.flush()
    matching.request_rematch(db, WantedPart.interchange_part_id == part_id)
    db.commit()


def vote(
    db: Session, user: User, part_id: int, fitment_id: int, fits: bool | None
) -> InterchangePart:
    """Confirm or dispute a fitment someone else shared. None takes the vote back."""
    part = get_visible(db, user, part_id)
    if not part.is_public or part.owner_id == user.id:
        raise InterchangePartReadOnlyError(part_id)
    # Serializes votes with each other and with edits, so the totals can't drift.
    db.execute(select(InterchangePart.id).where(InterchangePart.id == part_id).with_for_update())
    fitment = db.scalar(
        select(PartFitment)
        .where(
            PartFitment.id == fitment_id,
            PartFitment.interchange_part_id == part_id,
            PartFitment.retired_at.is_(None),
        )
        .execution_options(populate_existing=True)
    )
    if fitment is None:  # edited since the page loaded
        raise InterchangePartNotFoundError(fitment_id)
    db.execute(
        delete(FitmentVote).where(
            FitmentVote.fitment_id == fitment_id, FitmentVote.user_id == user.id
        )
    )
    if fits is not None:
        db.execute(insert(FitmentVote).values(fitment_id=fitment_id, user_id=user.id, fits=fits))
    confirms, disputes = db.execute(
        select(func.count().filter(FitmentVote.fits), func.count().filter(~FitmentVote.fits)).where(
            FitmentVote.fitment_id == fitment_id
        )
    ).one()
    fitment.confirm_count, fitment.dispute_count = confirms, disputes
    db.flush()
    # It may have crossed the line where it stops (or starts) matching.
    matching.request_rematch(db, WantedPart.interchange_part_id == part_id)
    db.commit()
    matching.match_user_parts_now(db, user.id)
    return get_visible(db, user, part_id)


def votes_by(db: Session, user: User) -> dict[int, bool]:
    rows = db.execute(
        select(FitmentVote.fitment_id, FitmentVote.fits).where(FitmentVote.user_id == user.id)
    )
    return {fitment_id: fits for fitment_id, fits in rows}


def replace_fitments(
    db: Session,
    part: InterchangePart,
    fitments: Sequence[FitmentInput],
    *,
    keep_unchanged: bool = True,
) -> bool:
    """Swap in new fitments, and have linked wanted parts rechecked. The caller commits.

    Unchanged ones keep their rows, and so their votes. Returns False if nothing changed.
    """
    current = db.scalars(
        select(PartFitment)
        .where(PartFitment.interchange_part_id == part.id, PartFitment.retired_at.is_(None))
        .order_by(PartFitment.id)
    ).all()
    # Compared as they are: two identical fitments are harmless, so duplicates aren't counted.
    before = {_as_input(f): f.id for f in current} if keep_unchanged else {}
    kept = {before[f] for f in fitments if f in before}
    added = [f for f in fitments if f not in before]
    removed = [f.id for f in current if f.id not in kept]
    if not added and not removed:
        return False
    db.execute(
        update(PartFitment)
        .where(PartFitment.id.in_(removed))
        .values(retired_at=func.now())
        .execution_options(synchronize_session=False)
    )
    db.add_all(PartFitment(interchange_part_id=part.id, **vars(f)) for f in added)
    db.flush()
    matching.request_rematch(db, WantedPart.interchange_part_id == part.id)
    return True


def _as_input(f: PartFitment) -> FitmentInput:
    return FitmentInput(
        make_id=f.make_id, model_id=f.model_id,
        year_start=f.year_start, year_end=f.year_end, body_style_id=f.body_style_id,
        source_kind=f.source_kind,  # type: ignore[arg-type]  # a CHECK limits the values
        source=f.source, source_url=f.source_url, check_note=f.check_note,
    )  # fmt: skip
