"""Look a number up: which library parts carry it, and which cars those came from.

Matches are exact once case, spaces and punctuation are ignored. A near miss is never offered:
one digit away is a different part, and a wrong fit costs more than no answer.
"""

import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Literal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.interchange import InterchangePart, PartFitment
from app.models.user import User
from app.services import interchange
from app.services.interchange import Confidence
from app.services.vehicles import VehicleSpec

MIN_LENGTH = 4  # shorter ones are never whole part numbers, just noise
MatchedOn = Literal["part_number", "casting_number"]


class PartNumberError(Exception):
    pass


@dataclass(frozen=True)
class NumberMatch:
    part: InterchangePart
    matched_on: MatchedOn
    matched_number: str
    """As the library writes it."""
    others: list[str]
    """The rest of the pair or set, e.g. the other side's number."""


@dataclass(frozen=True)
class VehicleRun:
    vehicle: VehicleSpec
    confidence: Confidence


def split_numbers(text: str | None) -> dict[str, str]:
    """Normalized number → as written. Must agree with `_keys_of` in models.interchange."""
    pieces = re.split(r"[/,;&]", text or "")
    keyed = {re.sub(r"[^A-Za-z0-9]", "", p).upper(): p.strip() for p in pieces}
    return {key: written for key, written in keyed.items() if key}


def lookup(db: Session, user: User, number: str) -> list[NumberMatch]:
    """Every visible part with this number. Part numbers come before castings, and the shared
    library before what users entered."""
    keys = list(split_numbers(number))
    if not keys or any(len(k) < MIN_LENGTH or not re.search(r"\d", k) for k in keys):
        raise PartNumberError(
            f"Enter the whole number: at least {MIN_LENGTH} letters and digits, with a digit in it"
        )
    p = InterchangePart
    parts = db.scalars(
        select(p)
        .where(
            interchange.visible_to(user.id),
            or_(p.part_number_keys.overlap(keys), p.casting_number_keys.overlap(keys)),
        )
        .options(selectinload(p.fitments))
        .order_by(p.is_sample, p.owner_id.is_not(None), func.lower(p.name), p.id)
        .execution_options(populate_existing=True)
    ).all()
    found = [_explain(part, keys) for part in parts]
    return sorted(found, key=lambda m: m.matched_on != "part_number")


def _explain(part: InterchangePart, keys: Sequence[str]) -> NumberMatch:
    columns: list[tuple[MatchedOn, str | None]] = [
        ("part_number", part.part_number),
        ("casting_number", part.casting_numbers),
    ]
    for matched_on, text in columns:
        numbers = split_numbers(text)
        hits = [written for key, written in numbers.items() if key in keys]
        if hits:
            others = [written for key, written in numbers.items() if key not in keys]
            return NumberMatch(part, matched_on, " / ".join(hits), others)
    raise AssertionError(f"part {part.id} matched in SQL but not here")


def vehicle_runs(part: InterchangePart, viewer_id: int) -> list[VehicleRun]:
    """The part's vehicles with neighbouring years joined up: books cover a year or two each,
    so one car is often several fitments. Only claims we're equally sure of are joined."""
    groups: dict[tuple[int, int, int | None, Confidence], list[PartFitment]] = defaultdict(list)
    for f in part.fitments:
        sure = interchange.confidence(part, f, viewer_id)
        groups[(f.make_id, f.model_id, f.body_style_id, sure)].append(f)
    runs: list[VehicleRun] = []
    for (make_id, model_id, body_style_id, sure), fitments in groups.items():
        current: VehicleSpec | None = None
        for f in sorted(fitments, key=lambda f: f.year_start):
            if current is not None and f.year_start <= current.year_end + 1:
                current = replace(current, year_end=max(current.year_end, f.year_end))
                continue
            if current is not None:
                runs.append(VehicleRun(current, sure))
            current = VehicleSpec(
                f.year_start, f.year_end,
                make_id=make_id, model_id=model_id, body_style_id=body_style_id,
            )  # fmt: skip
        if current is not None:
            runs.append(VehicleRun(current, sure))
    return runs
