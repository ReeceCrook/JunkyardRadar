"""Wanted-list business logic: ownership, validation and descriptions.

Validation is against the catalog, with messages meant for people:
- a *model* or *platform* criterion that covers no production years is rejected, because
  it can never match ("Camaro, 1960–1965" was a mistake, so tell the user now);
- a *make-only* criterion is allowed even if the catalog lists no model in those years:
  the catalog doesn't list every model a make built, and make-level matching also
  catches yard vehicles whose model couldn't be resolved.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.user import User
from app.models.wanted import WantedPart, WantedPartCriterion
from app.services import matching
from app.services.catalog import MIN_YEAR, CatalogIndex, CoveredModel, max_year

MAX_PARTS_PER_USER = 200
MAX_CRITERIA_PER_PART = 10


class WantedPartNotFoundError(Exception):
    pass


class WantedPartValidationError(Exception):
    pass


@dataclass(frozen=True)
class CriterionInput:
    year_start: int
    year_end: int
    platform_id: int | None = None
    make_id: int | None = None
    model_id: int | None = None
    body_style_id: int | None = None
    engine_id: int | None = None


def _validate(idx: CatalogIndex, criteria: Sequence[CriterionInput]) -> None:
    if not 1 <= len(criteria) <= MAX_CRITERIA_PER_PART:
        raise WantedPartValidationError(
            f"A wanted part needs between 1 and {MAX_CRITERIA_PER_PART} vehicle criteria"
        )
    top = max_year()
    for n, c in enumerate(criteria, start=1):
        where = f"Vehicle {n}"
        if not (MIN_YEAR <= c.year_start <= c.year_end <= top):
            raise WantedPartValidationError(
                f"{where}: years must run from {MIN_YEAR} to {top}, oldest first"
            )
        if c.platform_id is not None:
            if c.platform_id not in idx.platforms:
                raise WantedPartValidationError(f"{where}: unknown platform")
            if not idx.covered_models(
                platform_id=c.platform_id, make_id=None, model_id=None,
                year_start=c.year_start, year_end=c.year_end,
            ):  # fmt: skip
                p = idx.platforms[c.platform_id]
                raise WantedPartValidationError(
                    f"{where}: nothing was built on the {p.name} in "
                    f"{c.year_start}–{c.year_end} (used {idx.platform_runs(c.platform_id)})"
                )
        else:
            if c.make_id not in idx.makes:
                raise WantedPartValidationError(f"{where}: unknown make")
            if c.model_id is not None:
                model = idx.models.get(c.model_id)
                if model is None or model.make_id != c.make_id:
                    raise WantedPartValidationError(
                        f"{where}: that model isn't a {idx.makes[c.make_id].name}"
                    )
                if not idx.covered_models(
                    platform_id=None, make_id=c.make_id, model_id=c.model_id,
                    year_start=c.year_start, year_end=c.year_end,
                ):  # fmt: skip
                    raise WantedPartValidationError(
                        f"{where}: the {idx.makes[c.make_id].name} {model.name} wasn't built in "
                        f"{c.year_start}–{c.year_end} (built {idx.model_runs(c.model_id)})"
                    )
        if c.body_style_id is not None and c.body_style_id not in idx.body_styles:
            raise WantedPartValidationError(f"{where}: unknown body style")
        if c.engine_id is not None and c.engine_id not in idx.engines:
            raise WantedPartValidationError(f"{where}: unknown engine")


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


def list_parts(db: Session, user: User) -> Sequence[WantedPart]:
    return db.scalars(
        select(WantedPart)
        .where(WantedPart.user_id == user.id)
        .options(selectinload(WantedPart.criteria))
        .order_by(WantedPart.created_at.desc(), WantedPart.id.desc())
    ).all()


def get_part(db: Session, user: User, part_id: int) -> WantedPart:
    part = db.scalar(
        select(WantedPart)
        .where(WantedPart.id == part_id, WantedPart.user_id == user.id)
        .options(selectinload(WantedPart.criteria))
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
) -> WantedPart:
    count = db.scalar(select(func.count()).where(WantedPart.user_id == user.id)) or 0
    if count >= MAX_PARTS_PER_USER:
        raise WantedPartValidationError(f"Wanted lists are limited to {MAX_PARTS_PER_USER} parts")
    _validate(idx, criteria)
    part = WantedPart(
        user_id=user.id, name=name, notes=notes, is_active=is_active, criteria=_build(criteria)
    )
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
) -> WantedPart:
    """PATCH semantics: only fields in `fields_set` change. Criteria, if sent, are
    replaced wholesale. That's simpler for clients than diffing rows, and criteria have
    no identity worth preserving."""
    part = get_part(db, user, part_id)
    # Validate everything before changing anything, so a rejected PATCH leaves no
    # half-applied edits in the session.
    replace_criteria = "criteria" in fields_set and criteria is not None
    if replace_criteria:
        assert criteria is not None
        _validate(idx, criteria)
    if "name" in fields_set and name is not None:
        part.name = name
    if "notes" in fields_set:
        part.notes = notes
    if "is_active" in fields_set and is_active is not None:
        part.is_active = is_active
    if replace_criteria:
        assert criteria is not None
        part.criteria = _build(criteria)  # delete-orphan cascade removes the old rows
    rematch = replace_criteria or "is_active" in fields_set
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


def describe(idx: CatalogIndex, c: WantedPartCriterion) -> str:
    """One readable line, e.g. "GM A-body (RWD), 1968–1972, 2-door hardtop"."""
    if c.platform_id is not None and c.platform_id in idx.platforms:
        vehicle = idx.platforms[c.platform_id].name
    elif c.model_id is not None and c.model_id in idx.models:
        model = idx.models[c.model_id]
        vehicle = f"{idx.makes[model.make_id].name} {model.name}"
    elif c.make_id is not None and c.make_id in idx.makes:
        vehicle = f"Any {idx.makes[c.make_id].name}"
    else:
        vehicle = "Retired catalog entry"
    years = str(c.year_start) if c.year_start == c.year_end else f"{c.year_start}–{c.year_end}"
    parts = [vehicle, years]
    if c.body_style_id is not None and c.body_style_id in idx.body_styles:
        parts.append(idx.body_styles[c.body_style_id].name)
    if c.engine_id is not None and c.engine_id in idx.engines:
        parts.append(idx.engines[c.engine_id].name)
    return ", ".join(parts)


def coverage(idx: CatalogIndex, c: WantedPartCriterion) -> list[CoveredModel]:
    return idx.covered_models(
        platform_id=c.platform_id,
        make_id=c.make_id,
        model_id=c.model_id,
        year_start=c.year_start,
        year_end=c.year_end,
    )
