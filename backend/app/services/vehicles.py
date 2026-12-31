"""Naming, checking and describing a set of vehicles: "GM A-body, 1968–1972".

Shared by wanted-part criteria and interchange fitments.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from app.models.wanted import WantedPartCriterion
from app.services.catalog import MIN_YEAR, CatalogIndex, max_year


@dataclass(frozen=True)
class VehicleSpec:
    year_start: int
    year_end: int
    platform_id: int | None = None
    make_id: int | None = None
    model_id: int | None = None
    body_style_id: int | None = None
    engine_id: int | None = None


def validate_vehicles(
    idx: CatalogIndex, vehicles: Sequence[VehicleSpec], error: type[Exception]
) -> None:
    """Raise `error`, with a message meant for people, for the first vehicle that's wrong."""
    top = max_year()
    for n, c in enumerate(vehicles, start=1):
        where = f"Vehicle {n}"
        if not (MIN_YEAR <= c.year_start <= c.year_end <= top):
            raise error(f"{where}: years must run from {MIN_YEAR} to {top}, oldest first")
        if c.platform_id is not None:
            if c.platform_id not in idx.platforms:
                raise error(f"{where}: unknown platform")
            if not idx.covered_models(
                platform_id=c.platform_id, make_id=None, model_id=None,
                year_start=c.year_start, year_end=c.year_end,
            ):  # fmt: skip
                p = idx.platforms[c.platform_id]
                raise error(
                    f"{where}: nothing was built on the {p.name} in "
                    f"{c.year_start}–{c.year_end} (used {idx.platform_runs(c.platform_id)})"
                )
        else:
            if c.make_id not in idx.makes:
                raise error(f"{where}: unknown make")
            if c.model_id is not None:
                model = idx.models.get(c.model_id)
                if model is None or model.make_id != c.make_id:
                    raise error(f"{where}: that model isn't a {idx.makes[c.make_id].name}")
                if not idx.covered_models(
                    platform_id=None, make_id=c.make_id, model_id=c.model_id,
                    year_start=c.year_start, year_end=c.year_end,
                ):  # fmt: skip
                    raise error(
                        f"{where}: the {idx.makes[c.make_id].name} {model.name} wasn't built in "
                        f"{c.year_start}–{c.year_end} (built {idx.model_runs(c.model_id)})"
                    )
        if c.body_style_id is not None and c.body_style_id not in idx.body_styles:
            raise error(f"{where}: unknown body style")
        if c.engine_id is not None and c.engine_id not in idx.engines:
            raise error(f"{where}: unknown engine")


def describe(idx: CatalogIndex, c: VehicleSpec | WantedPartCriterion) -> str:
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
