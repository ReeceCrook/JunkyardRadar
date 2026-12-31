"""Load the shared part library from YAML. Idempotent.

Two files, never mixed: data/interchange.yaml is real and loads on every backend start.
data/interchange_sample.yaml is made up, is marked `is_sample` in the database, and is loaded
only by `make seed`, never in production.

A part that disappears from its file is retired: it stops matching, but past matches and the
wanted parts that link to it keep the reference. Putting it back un-retires it.
"""

from pathlib import Path
from typing import Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.catalog import BodyStyle, Make, Model
from app.models.interchange import InterchangePart
from app.services import interchange
from app.services.catalog import CatalogIndex
from app.services.interchange import FitmentInput, InterchangeValidationError, SourceKind
from app.services.vehicles import validate_vehicles

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
LIBRARY_PATH = DATA_DIR / "interchange.yaml"
SAMPLE_PATH = DATA_DIR / "interchange_sample.yaml"

SAMPLE_PREFIX = "SAMPLE "


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class FitmentSpec(_Strict):
    """One vehicle (`make` and `model`), or several that share the rest (`vehicles`)."""

    make: str | None = None
    model: str | None = None
    vehicles: dict[str, list[str]] | None = Field(default=None, min_length=1)
    years: tuple[int, int]
    body_style: str | None = None
    source_kind: SourceKind
    source: str = Field(min_length=3, max_length=300)
    source_url: HttpUrl | None = None
    check: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def _one_way(self) -> Self:
        if (self.make is None) != (self.model is None) or (self.make is None) == (
            self.vehicles is None
        ):
            raise ValueError("give a make and model, or vehicles, not both")
        return self

    def names(self) -> list[tuple[str, str]]:
        if self.make is not None and self.model is not None:
            return [(self.make, self.model)]
        return [(make, m) for make, models in (self.vehicles or {}).items() for m in models]


class PartSpec(_Strict):
    slug: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=80)
    name: str = Field(min_length=1, max_length=120)
    part_number: str | None = Field(default=None, max_length=60)
    casting_numbers: str | None = Field(default=None, max_length=200)
    notes: str | None = None
    fitments: list[FitmentSpec] = Field(min_length=1, max_length=interchange.MAX_FITMENTS)


class LibrarySpec(_Strict):
    parts: list[PartSpec]

    @model_validator(mode="after")
    def _unique(self) -> Self:
        slugs = [p.slug for p in self.parts]
        if len(slugs) != len(set(slugs)):
            raise ValueError("duplicate slug")
        return self


def read_library(path: Path = LIBRARY_PATH) -> LibrarySpec:
    with path.open(encoding="utf-8") as f:
        return LibrarySpec.model_validate(yaml.safe_load(f))


def load_library(db: Session, spec: LibrarySpec | None = None) -> int:
    return _load(db, spec or read_library(), sample=False)


def load_samples(db: Session, spec: LibrarySpec | None = None) -> int:
    """Made-up fitments for the demo. Does nothing in production."""
    if get_settings().env == "prod":
        return 0
    return _load(db, spec or read_library(SAMPLE_PATH), sample=True)


def _load(db: Session, spec: LibrarySpec, *, sample: bool) -> int:
    idx = CatalogIndex.load(db)
    for ps in spec.parts:
        if ps.name.startswith(SAMPLE_PREFIX) != sample:
            raise InterchangeValidationError(
                f"{ps.slug}: sample names, and only those, must start with {SAMPLE_PREFIX!r}"
            )
        # FOR UPDATE: see services.interchange._get_own_locked.
        part = db.scalar(
            select(InterchangePart).where(InterchangePart.slug == ps.slug).with_for_update()
        ) or InterchangePart(slug=ps.slug, is_sample=sample)
        if part.is_sample != sample:
            raise InterchangeValidationError(f"{ps.slug} is in both the library and the samples")
        fitments = [
            _to_input(db, ps.slug, f, make, model) for f in ps.fitments for make, model in f.names()
        ]
        validate_vehicles(idx, [f.vehicle() for f in fitments], InterchangeValidationError)
        part.name, part.part_number, part.notes = ps.name, ps.part_number, ps.notes
        part.casting_numbers = ps.casting_numbers
        part.retired_at = None
        db.add(part)
        db.flush()
        interchange.replace_fitments(db, part, fitments)
    gone = db.scalars(
        select(InterchangePart)
        .where(
            InterchangePart.owner_id.is_(None),
            InterchangePart.is_sample.is_(sample),
            InterchangePart.retired_at.is_(None),
            InterchangePart.slug.not_in([p.slug for p in spec.parts]),
        )
        .with_for_update()
    ).all()
    for part in gone:
        part.retired_at = func.now()
        interchange.replace_fitments(db, part, [])
    db.commit()
    return len(spec.parts)


def _to_input(
    db: Session, slug: str, f: FitmentSpec, make_name: str, model_name: str
) -> FitmentInput:
    model = db.scalar(
        select(Model)
        .join(Make)
        .where(Make.name == make_name, Model.name == model_name, Model.retired_at.is_(None))
    )
    if model is None:
        raise InterchangeValidationError(f"{slug}: no {make_name} {model_name} in the catalog")
    body_id = None
    if f.body_style is not None:
        body_id = db.scalar(select(BodyStyle.id).where(BodyStyle.code == f.body_style))
        if body_id is None:
            raise InterchangeValidationError(f"{slug}: unknown body style {f.body_style}")
    return FitmentInput(
        make_id=model.make_id, model_id=model.id,
        year_start=f.years[0], year_end=f.years[1], body_style_id=body_id,
        source_kind=f.source_kind, source=f.source,
        source_url=str(f.source_url) if f.source_url else None, check_note=f.check,
    )  # fmt: skip
