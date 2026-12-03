"""Turn a source's raw make/model/body text into catalog IDs.

Yards spell things every way imaginable: "CHEVY", "Chev", "F-150", "f150", "'CUDA".
We compare *normalized keys*: uppercase with everything but letters and digits removed,
so punctuation and spacing differences need no alias at all.

Model resolution order for a given make and year:
  1. a year-scoped alias whose range contains the year ("MALIBU" in 1970 → Chevelle)
  2. the model's own name ("MALIBU" in 1980 → Malibu)
  3. an unscoped alias ("CHEVY II" → Nova)

The resolver loads the whole alias vocabulary once (a few thousand short strings) and
then resolves in memory, so ingesting a 500-car yard costs one query, not 1,500.
"""

import re
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalog import BodyStyle, Make, MakeAlias, Model, ModelAlias

_NON_ALNUM = re.compile(r"[^A-Z0-9]")


def normalize_key(text: str) -> str:
    return _NON_ALNUM.sub("", text.upper())


@dataclass(frozen=True, slots=True)
class Resolution:
    make_id: int | None
    model_id: int | None
    body_style_id: int | None

    @property
    def resolved(self) -> bool:
        return self.make_id is not None and self.model_id is not None


@dataclass(frozen=True, slots=True)
class _ScopedAlias:
    model_id: int
    year_start: int
    year_end: int


@dataclass
class VehicleResolver:
    make_by_key: dict[str, int] = field(default_factory=dict)
    # (make_id, key) → model_id, for model names and unscoped aliases.
    model_by_name: dict[tuple[int, str], int] = field(default_factory=dict)
    model_by_alias: dict[tuple[int, str], int] = field(default_factory=dict)
    scoped: dict[tuple[int, str], list[_ScopedAlias]] = field(default_factory=dict)
    body_by_key: dict[str, int] = field(default_factory=dict)

    @classmethod
    def load(cls, db: Session) -> "VehicleResolver":
        r = cls()
        # Retired rows (gone from catalog.yaml) are skipped: see catalog_loader.
        for make in db.scalars(select(Make).where(Make.retired_at.is_(None))):
            r.make_by_key[normalize_key(make.name)] = make.id
            r.make_by_key[normalize_key(make.slug)] = make.id
        for alias in db.scalars(select(MakeAlias)):
            r.make_by_key[alias.alias] = alias.make_id
        for model in db.scalars(select(Model).where(Model.retired_at.is_(None))):
            r.model_by_name[(model.make_id, normalize_key(model.name))] = model.id
        for ma in db.scalars(select(ModelAlias)):
            key = (ma.make_id, ma.alias)
            if ma.year_start is None:
                r.model_by_alias[key] = ma.model_id
            else:
                end = ma.year_end if ma.year_end is not None else 9999
                r.scoped.setdefault(key, []).append(_ScopedAlias(ma.model_id, ma.year_start, end))
        for body in db.scalars(select(BodyStyle)):
            r.body_by_key[normalize_key(body.code)] = body.id
            r.body_by_key[normalize_key(body.name)] = body.id
            for a in body.aliases:
                r.body_by_key[normalize_key(a)] = body.id
        return r

    def resolve_make(self, raw_make: str) -> int | None:
        return self.make_by_key.get(normalize_key(raw_make))

    def resolve_model(self, make_id: int, raw_model: str, year: int) -> int | None:
        key = (make_id, normalize_key(raw_model))
        for s in self.scoped.get(key, ()):
            if s.year_start <= year <= s.year_end:
                return s.model_id
        return self.model_by_name.get(key) or self.model_by_alias.get(key)

    def resolve_body(self, raw_body: str | None) -> int | None:
        return self.body_by_key.get(normalize_key(raw_body)) if raw_body else None

    def resolve(
        self, *, raw_make: str, raw_model: str, year: int, raw_body: str | None
    ) -> Resolution:
        make_id = self.resolve_make(raw_make)
        model_id = self.resolve_model(make_id, raw_model, year) if make_id is not None else None
        return Resolution(make_id, model_id, self.resolve_body(raw_body))
