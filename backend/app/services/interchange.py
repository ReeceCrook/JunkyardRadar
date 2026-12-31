"""Interchange parts: who can see and change them, and validation.

Everyone sees the shared library; the parts a user enters are theirs alone. Changing a part's
fitments rechecks every wanted part linked to it.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, selectinload

from app.models.interchange import InterchangePart, PartFitment
from app.models.user import User
from app.models.wanted import WantedPart
from app.services import matching
from app.services.catalog import CatalogIndex
from app.services.vehicles import VehicleSpec, validate_vehicles

MAX_FITMENTS = 100
MAX_INTERCHANGE_PARTS_PER_USER = 200

SourceKind = Literal["factory_book", "first_hand", "secondhand"]
Confidence = Literal["high", "medium", "low", "sample"]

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


def confidence(part: InterchangePart, fitment: PartFitment) -> Confidence:
    return "sample" if part.is_sample else CONFIDENCE[fitment.source_kind]


def list_visible(db: Session, user: User) -> Sequence[InterchangePart]:
    return db.scalars(
        select(InterchangePart)
        .where(
            InterchangePart.retired_at.is_(None),
            or_(InterchangePart.owner_id == user.id, InterchangePart.owner_id.is_(None)),
        )
        .options(selectinload(InterchangePart.fitments))
        .order_by(func.lower(InterchangePart.name), InterchangePart.id)
        .execution_options(populate_existing=True)
    ).all()


def get_visible(db: Session, user: User, part_id: int) -> InterchangePart:
    part = db.scalar(
        select(InterchangePart)
        .where(
            InterchangePart.id == part_id,
            InterchangePart.retired_at.is_(None),
            # Another user's part is "not found", so its existence isn't given away.
            or_(InterchangePart.owner_id == user.id, InterchangePart.owner_id.is_(None)),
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
    notes: str | None,
    fitments: Sequence[FitmentInput],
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
    part = InterchangePart(owner_id=user.id, name=name, part_number=part_number, notes=notes)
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
    notes: str | None,
    fitments: Sequence[FitmentInput],
) -> InterchangePart:
    part = _get_own_locked(db, user, part_id)
    _validate(idx, fitments)
    part.name, part.part_number, part.notes = name, part_number, notes
    changed = replace_fitments(db, part, fitments)
    db.commit()
    if changed:
        matching.match_user_parts_now(db, user.id)
    return get_visible(db, user, part_id)


def delete_part(db: Session, user: User, part_id: int) -> None:
    part = _get_own_locked(db, user, part_id)
    using = db.scalars(
        select(WantedPart.name)
        .where(WantedPart.interchange_part_id == part_id)
        .order_by(WantedPart.name)
    ).all()
    if using:
        # Unlinking for them could leave a wanted part that matches nothing.
        raise InterchangePartInUseError(
            f"Still used on your wanted list by: {', '.join(using)}. Change that first."
        )
    part.retired_at = func.now()
    db.commit()


def replace_fitments(db: Session, part: InterchangePart, fitments: Sequence[FitmentInput]) -> bool:
    """Swap in new fitments, and have linked wanted parts rechecked. The caller commits.

    Does nothing (and returns False) if they're the same as before.
    """
    current = db.scalars(
        select(PartFitment)
        .where(PartFitment.interchange_part_id == part.id, PartFitment.retired_at.is_(None))
        .order_by(PartFitment.id)
    ).all()
    before = [
        FitmentInput(
            make_id=f.make_id, model_id=f.model_id,
            year_start=f.year_start, year_end=f.year_end, body_style_id=f.body_style_id,
            source_kind=f.source_kind,  # type: ignore[arg-type]  # a CHECK limits the values
            source=f.source, source_url=f.source_url, check_note=f.check_note,
        )
        for f in current
    ]  # fmt: skip
    if before == list(fitments):
        return False
    db.execute(
        update(PartFitment)
        .where(PartFitment.interchange_part_id == part.id, PartFitment.retired_at.is_(None))
        .values(retired_at=func.now())
        .execution_options(synchronize_session=False)
    )
    db.add_all(PartFitment(interchange_part_id=part.id, **vars(f)) for f in fitments)
    db.flush()
    matching.request_rematch(db, WantedPart.interchange_part_id == part.id)
    return True
