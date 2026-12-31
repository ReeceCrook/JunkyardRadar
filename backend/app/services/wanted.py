"""Wanted-list business logic: ownership, validation and descriptions.

Validation is against the catalog, with messages meant for people:
- a *model* or *platform* criterion that covers no production years is rejected, because
  it can never match ("Camaro, 1960–1965" was a mistake, so tell the user now);
- a *make-only* criterion is allowed even if the catalog lists no model in those years:
  the catalog doesn't list every model a make built, and make-level matching also
  catches yard vehicles whose model couldn't be resolved.
"""

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.interchange import InterchangePart
from app.models.user import User
from app.models.wanted import WantedPart, WantedPartCriterion
from app.services import interchange, matching
from app.services.catalog import CatalogIndex, CoveredModel
from app.services.vehicles import VehicleSpec, validate_vehicles

MAX_PARTS_PER_USER = 200
MAX_CRITERIA_PER_PART = 10


class WantedPartNotFoundError(Exception):
    pass


class WantedPartValidationError(Exception):
    pass


# A criterion is any set of vehicles: a platform, a make or a model.
CriterionInput = VehicleSpec


def _validate(
    idx: CatalogIndex, criteria: Sequence[CriterionInput], interchange_part_id: int | None
) -> None:
    if len(criteria) > MAX_CRITERIA_PER_PART:
        raise WantedPartValidationError(
            f"A wanted part can list up to {MAX_CRITERIA_PER_PART} vehicles"
        )
    if not criteria and interchange_part_id is None:
        raise WantedPartValidationError(
            "List at least one vehicle, or choose a part from the library"
        )
    validate_vehicles(idx, criteria, WantedPartValidationError)


def _check_link(db: Session, user: User, interchange_part_id: int) -> None:
    """The part must exist and be visible. Locked until commit, so it can't be deleted, or its
    fitments changed, before this link is there to be found."""
    try:
        interchange.get_visible(db, user, interchange_part_id)
    except interchange.InterchangePartNotFoundError:
        raise WantedPartValidationError("That library part doesn't exist any more") from None
    locked = db.scalar(
        select(InterchangePart.id)
        .where(InterchangePart.id == interchange_part_id, InterchangePart.retired_at.is_(None))
        .with_for_update(read=True, key_share=True)
    )
    if locked is None:
        raise WantedPartValidationError("That library part doesn't exist any more")


def _build(criteria: Sequence[CriterionInput]) -> list[WantedPartCriterion]:
    return [
        WantedPartCriterion(
            platform_id=c.platform_id,
            make_id=c.make_id if c.platform_id is None else None,
            model_id=c.model_id if c.platform_id is None else None,
            year_start=c.year_start,
            year_end=c.year_end,
            body_style_id=c.body_style_id,
            engine_id=c.engine_id,
        )
        for c in criteria
    ]


# --- queries and commands ------------------------------------------------------------


_LOAD = (
    selectinload(WantedPart.criteria),
    selectinload(WantedPart.interchange_part).selectinload(InterchangePart.fitments),
)


def list_parts(db: Session, user: User) -> Sequence[WantedPart]:
    return db.scalars(
        select(WantedPart)
        .where(WantedPart.user_id == user.id)
        .options(*_LOAD)
        .order_by(WantedPart.created_at.desc(), WantedPart.id.desc())
        .execution_options(populate_existing=True)
    ).all()


def get_part(db: Session, user: User, part_id: int) -> WantedPart:
    part = db.scalar(
        select(WantedPart)
        .where(WantedPart.id == part_id, WantedPart.user_id == user.id)
        .options(*_LOAD)
        .execution_options(populate_existing=True)
    )
    if part is None:
        # Same answer whether it doesn't exist or belongs to someone else: don't confirm
        # that another user's part ID exists.
        raise WantedPartNotFoundError(part_id)
    return part


def create_part(
    db: Session,
    user: User,
    idx: CatalogIndex,
    *,
    name: str,
    notes: str | None,
    is_active: bool,
    criteria: Sequence[CriterionInput],
    interchange_part_id: int | None = None,
) -> WantedPart:
    count = db.scalar(select(func.count()).where(WantedPart.user_id == user.id)) or 0
    if count >= MAX_PARTS_PER_USER:
        raise WantedPartValidationError(f"Wanted lists are limited to {MAX_PARTS_PER_USER} parts")
    _validate(idx, criteria, interchange_part_id)
    if interchange_part_id is not None:
        _check_link(db, user, interchange_part_id)
    part = WantedPart(
        user_id=user.id, name=name, notes=notes, is_active=is_active, criteria=_build(criteria),
        interchange_part_id=interchange_part_id,
    )  # fmt: skip
    db.add(part)
    db.commit()
    matching.match_user_parts_now(db, user.id)  # against cars already in the yards
    return get_part(db, user, part.id)


def update_part(
    db: Session,
    user: User,
    idx: CatalogIndex,
    part_id: int,
    *,
    fields_set: set[str],
    name: str | None = None,
    notes: str | None = None,
    is_active: bool | None = None,
    criteria: Sequence[CriterionInput] | None = None,
    interchange_part_id: int | None = None,
) -> WantedPart:
    """PATCH semantics: only fields in `fields_set` change. Criteria, if sent, are
    replaced wholesale. That's simpler for clients than diffing rows, and criteria have
    no identity worth preserving."""
    part = get_part(db, user, part_id)
    # Validate everything before changing anything, so a rejected PATCH leaves no
    # half-applied edits in the session.
    replace_criteria = "criteria" in fields_set and criteria is not None
    link = interchange_part_id if "interchange_part_id" in fields_set else part.interchange_part_id
    relink = link != part.interchange_part_id
    if replace_criteria:
        assert criteria is not None
        _validate(idx, criteria, link)
    elif not part.criteria and link is None:
        _validate(idx, [], link)
    if relink and link is not None:
        _check_link(db, user, link)
    if "name" in fields_set and name is not None:
        part.name = name
    if "notes" in fields_set:
        part.notes = notes
    if "is_active" in fields_set and is_active is not None:
        part.is_active = is_active
    if replace_criteria:
        assert criteria is not None
        part.criteria = _build(criteria)  # delete-orphan cascade removes the old rows
    part.interchange_part_id = link
    rematch = replace_criteria or relink or "is_active" in fields_set
    if rematch:
        db.flush()
        matching.request_rematch(db, WantedPart.id == part.id)
    db.commit()
    if rematch:
        matching.match_user_parts_now(db, user.id)
    return get_part(db, user, part.id)


def delete_part(db: Session, user: User, part_id: int) -> None:
    db.delete(get_part(db, user, part_id))
    db.commit()


# --- descriptions ----------------------------------------------------------------------


def coverage(idx: CatalogIndex, c: WantedPartCriterion) -> list[CoveredModel]:
    return idx.covered_models(
        platform_id=c.platform_id,
        make_id=c.make_id,
        model_id=c.model_id,
        year_start=c.year_start,
        year_end=c.year_end,
    )
