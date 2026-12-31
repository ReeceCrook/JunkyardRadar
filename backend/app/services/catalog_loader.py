"""Load `data/catalog.yaml` into the catalog tables. Idempotent.

- Makes, models, platforms, body styles and engines are upserted by natural key (slug or
  code) and never deleted: yard vehicles and wanted parts reference them by ID.
- A make or model that disappears from the YAML (e.g. renamed) is marked `retired_at`,
  which removes it from name resolution, so an orphaned row can't keep claiming yard
  listings that now belong to its replacement. Reappearing in the YAML un-retires it.
- Generations and aliases are replaced wholesale on every load; nothing references them
  by ID, so the YAML stays the single source of truth.
"""

import re
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

import yaml
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.models.catalog import (
    BodyStyle,
    Engine,
    Make,
    MakeAlias,
    Model,
    ModelAlias,
    ModelGeneration,
    Platform,
)
from app.models.wanted import WantedPart, WantedPartCriterion
from app.services import matching
from app.services.vehicle_resolver import normalize_key

CATALOG_PATH = Path(__file__).resolve().parents[2] / "data" / "catalog.yaml"

MIN_YEAR, MAX_YEAR = 1900, 2100


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


# --- YAML schema (validated before anything touches the database) -------------------

Str = Annotated[str, BeforeValidator(str)]  # YAML reads `442` as an int


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class YearRange(_Strict):
    start: int
    end: int | None

    @model_validator(mode="before")
    @classmethod
    def _from_list(cls, v: Any) -> Any:
        if isinstance(v, list) and len(v) == 2:
            return {"start": v[0], "end": v[1]}
        return v

    @model_validator(mode="after")
    def _ordered(self) -> "YearRange":
        if not MIN_YEAR <= self.start <= MAX_YEAR:
            raise ValueError(f"year {self.start} out of range")
        if self.end is not None and self.end < self.start:
            raise ValueError(f"year range {self.start}–{self.end} is reversed")
        return self

    def overlaps(self, other: "YearRange") -> bool:
        self_end = self.end or MAX_YEAR
        other_end = other.end or MAX_YEAR
        return self.start <= other_end and other.start <= self_end


class GenerationSpec(_Strict):
    years: YearRange
    platform: str | None = None
    name: str | None = None
    notes: str | None = None


class ScopedAliasSpec(_Strict):
    name: Str
    years: YearRange


class ModelSpec(_Strict):
    name: Str
    aliases: list[Str] = Field(default_factory=list)
    scoped_aliases: list[ScopedAliasSpec] = Field(default_factory=list)
    generations: list[GenerationSpec] = Field(min_length=1)


class MakeSpec(_Strict):
    name: str
    aliases: list[Str] = Field(default_factory=list)
    models: list[ModelSpec]


class PlatformSpec(_Strict):
    code: str
    name: str
    group: str
    notes: str | None = None


class BodyStyleSpec(_Strict):
    code: str
    name: str
    aliases: list[Str] = Field(default_factory=list)


class EngineSpec(_Strict):
    code: str
    name: str
    family: str | None = None
    displacement_cc: int | None = None


class CatalogSpec(_Strict):
    platforms: list[PlatformSpec]
    makes: list[MakeSpec]
    body_styles: list[BodyStyleSpec]
    engines: list[EngineSpec]

    @model_validator(mode="after")
    def _consistent(self) -> "CatalogSpec":
        """Reject data that would make resolution ambiguous."""
        platform_codes = {p.code for p in self.platforms}
        make_keys: dict[str, str] = {}
        for make in self.makes:
            for key in {normalize_key(make.name), *map(normalize_key, make.aliases)}:
                if make_keys.setdefault(key, make.name) != make.name:
                    raise ValueError(f"make key {key!r} used by {make_keys[key]} and {make.name}")

            unscoped: dict[str, str] = {}
            scoped: dict[str, list[tuple[YearRange, str]]] = defaultdict(list)
            for model in make.models:
                for g in model.generations:
                    if g.platform is not None and g.platform not in platform_codes:
                        raise ValueError(f"{make.name} {model.name}: unknown platform {g.platform}")
                for key in {normalize_key(model.name), *map(normalize_key, model.aliases)}:
                    if unscoped.setdefault(key, model.name) != model.name:
                        raise ValueError(
                            f"{make.name}: {key!r} names both {unscoped[key]} and {model.name}"
                        )
                for sa in model.scoped_aliases:
                    key = normalize_key(sa.name)
                    for other_years, other_model in scoped[key]:
                        # Any overlap is an error, even within one model: the DB requires
                        # (make, alias, year_start) to be unique, so a duplicate would
                        # fail at load time instead of here.
                        if other_years.overlaps(sa.years):
                            raise ValueError(
                                f"{make.name}: scoped alias {key!r} overlaps for "
                                f"{other_model} and {model.name}"
                            )
                    scoped[key].append((sa.years, model.name))
        return self


def read_catalog(path: Path = CATALOG_PATH) -> CatalogSpec:
    with path.open(encoding="utf-8") as f:
        return CatalogSpec.model_validate(yaml.safe_load(f))


# --- Loading --------------------------------------------------------------------------


def _platform_years(db: Session) -> set[tuple[int, int, int, int | None]]:
    """Which models were on which platform, and when."""
    g = ModelGeneration
    rows = db.execute(
        select(g.model_id, g.platform_id, g.year_start, g.year_end).where(
            g.platform_id.is_not(None)
        )
    )
    return {(m, p, start, end) for m, p, start, end in rows if p is not None}


def load_catalog(db: Session, spec: CatalogSpec | None = None) -> dict[str, int]:
    spec = spec or read_catalog()

    platforms = {p.code: p for p in db.scalars(select(Platform))}
    for ps in spec.platforms:
        p = platforms.get(ps.code) or Platform(code=ps.code)
        p.name, p.manufacturer_group, p.notes = ps.name, ps.group, ps.notes
        db.add(p)
        platforms[ps.code] = p

    for bs in spec.body_styles:
        body = db.scalar(select(BodyStyle).where(BodyStyle.code == bs.code)) or BodyStyle(
            code=bs.code
        )
        body.name, body.aliases = bs.name, list(bs.aliases)
        db.add(body)

    for es in spec.engines:
        engine = db.scalar(select(Engine).where(Engine.code == es.code)) or Engine(code=es.code)
        engine.name, engine.family, engine.displacement_cc = es.name, es.family, es.displacement_cc
        db.add(engine)

    db.flush()

    # Aliases and generations are rebuilt from scratch.
    platform_years_before = _platform_years(db)
    db.execute(delete(MakeAlias))
    db.execute(delete(ModelAlias))
    db.execute(delete(ModelGeneration))

    model_count = 0
    live_make_ids: set[int] = set()
    live_model_ids: set[int] = set()
    for ms in spec.makes:
        make = db.scalar(select(Make).where(Make.slug == slugify(ms.name))) or Make(
            slug=slugify(ms.name)
        )
        make.name = ms.name
        make.retired_at = None
        db.add(make)
        db.flush()
        live_make_ids.add(make.id)

        for alias in {normalize_key(a) for a in ms.aliases} - {normalize_key(ms.name)}:
            db.add(MakeAlias(alias=alias, make_id=make.id))

        for mds in ms.models:
            slug = slugify(mds.name)
            model = db.scalar(
                select(Model).where(Model.make_id == make.id, Model.slug == slug)
            ) or Model(make_id=make.id, slug=slug)
            model.name = mds.name
            model.retired_at = None
            db.add(model)
            db.flush()
            live_model_ids.add(model.id)
            model_count += 1

            for g in mds.generations:
                db.add(
                    ModelGeneration(
                        model_id=model.id,
                        platform_id=platforms[g.platform].id if g.platform else None,
                        year_start=g.years.start,
                        year_end=g.years.end,
                        name=g.name,
                        notes=g.notes,
                    )
                )
            for alias in {normalize_key(a) for a in mds.aliases} - {normalize_key(mds.name)}:
                db.add(ModelAlias(make_id=make.id, alias=alias, model_id=model.id))
            for sa in mds.scoped_aliases:
                db.add(
                    ModelAlias(
                        make_id=make.id,
                        alias=normalize_key(sa.name),
                        model_id=model.id,
                        year_start=sa.years.start,
                        year_end=sa.years.end,
                    )
                )

    retired = datetime.now(UTC)
    db.execute(
        update(Make)
        .where(Make.id.not_in(live_make_ids), Make.retired_at.is_(None))
        .values(retired_at=retired)
    )
    db.execute(
        update(Model)
        .where(Model.id.not_in(live_model_ids), Model.retired_at.is_(None))
        .values(retired_at=retired)
    )

    db.flush()
    if _platform_years(db) != platform_years_before:
        # Platform criteria cover different cars now. (Make and model criteria go by the IDs
        # on each car, and ingestion rechecks a car when those change.)
        matching.request_rematch(
            db,
            WantedPart.criteria.any(WantedPartCriterion.platform_id.is_not(None)),
        )
    db.commit()
    return {
        "makes": len(spec.makes),
        "models": model_count,
        "platforms": len(spec.platforms),
        "body_styles": len(spec.body_styles),
        "engines": len(spec.engines),
    }
