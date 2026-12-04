"""Read-side view of the vehicle catalog: pickers, validation and coverage previews.

The catalog is small (a few hundred generation rows), so `CatalogIndex.load` reads it in
a handful of queries and answers everything else in memory. A request that validates and
describes ten criteria costs the same five queries as one that describes a single one.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalog import BodyStyle, Engine, Make, Model, ModelGeneration, Platform

MIN_YEAR = 1900


def max_year() -> int:
    """Next year's models go on sale this year."""
    return datetime.now(UTC).year + 1


@dataclass(frozen=True, slots=True)
class Generation:
    model_id: int
    platform_id: int | None
    year_start: int
    year_end: int | None
    name: str | None

    def overlaps(self, lo: int, hi: int) -> bool:
        return self.year_start <= hi and (self.year_end is None or self.year_end >= lo)


@dataclass(frozen=True, slots=True)
class CoveredModel:
    """A model a criterion covers, clipped to the years that actually overlap."""

    make_id: int
    make: str
    model_id: int
    model: str
    year_start: int
    year_end: int


@dataclass
class CatalogIndex:
    makes: dict[int, Make] = field(default_factory=dict)
    models: dict[int, Model] = field(default_factory=dict)
    platforms: dict[int, Platform] = field(default_factory=dict)
    body_styles: dict[int, BodyStyle] = field(default_factory=dict)
    engines: dict[int, Engine] = field(default_factory=dict)
    generations_by_model: dict[int, list[Generation]] = field(default_factory=dict)
    generations_by_platform: dict[int, list[Generation]] = field(default_factory=dict)

    @classmethod
    def load(cls, db: Session) -> "CatalogIndex":
        idx = cls()
        idx.makes = {m.id: m for m in db.scalars(select(Make).where(Make.retired_at.is_(None)))}
        idx.models = {
            m.id: m
            for m in db.scalars(select(Model).where(Model.retired_at.is_(None)))
            if m.make_id in idx.makes
        }
        idx.platforms = {p.id: p for p in db.scalars(select(Platform))}
        idx.body_styles = {b.id: b for b in db.scalars(select(BodyStyle))}
        idx.engines = {e.id: e for e in db.scalars(select(Engine))}
        by_model: dict[int, list[Generation]] = defaultdict(list)
        by_platform: dict[int, list[Generation]] = defaultdict(list)
        for g in db.scalars(select(ModelGeneration).order_by(ModelGeneration.year_start)):
            if g.model_id not in idx.models:
                continue
            gen = Generation(g.model_id, g.platform_id, g.year_start, g.year_end, g.name)
            by_model[g.model_id].append(gen)
            if g.platform_id is not None:
                by_platform[g.platform_id].append(gen)
        idx.generations_by_model = dict(by_model)
        idx.generations_by_platform = dict(by_platform)
        return idx

    # --- spans ---------------------------------------------------------------------

    @staticmethod
    def _span(gens: list[Generation]) -> tuple[int | None, int | None]:
        if not gens:
            return None, None
        start = min(g.year_start for g in gens)
        end = None if any(g.year_end is None for g in gens) else max(g.year_end or 0 for g in gens)
        return start, end

    @staticmethod
    def _runs(gens: list[Generation]) -> str:
        """Production runs with gaps shown, e.g. "1967–2002, 2010–2024"."""
        merged: list[list[int | None]] = []
        for g in sorted(gens, key=lambda g: g.year_start):
            if merged:
                last_end = merged[-1][1]
                if last_end is None or g.year_start <= last_end + 1:
                    if last_end is not None and (g.year_end is None or g.year_end > last_end):
                        merged[-1][1] = g.year_end
                    continue
            merged.append([g.year_start, g.year_end])
        return ", ".join(f"{lo}–{hi if hi is not None else 'present'}" for lo, hi in merged)

    def model_runs(self, model_id: int) -> str:
        return self._runs(self.generations_by_model.get(model_id, []))

    def platform_runs(self, platform_id: int) -> str:
        return self._runs(self.generations_by_platform.get(platform_id, []))

    def model_span(self, model_id: int) -> tuple[int | None, int | None]:
        return self._span(self.generations_by_model.get(model_id, []))

    def platform_span(self, platform_id: int) -> tuple[int | None, int | None]:
        return self._span(self.generations_by_platform.get(platform_id, []))

    # --- coverage --------------------------------------------------------------------

    def covered_models(
        self,
        *,
        platform_id: int | None,
        make_id: int | None,
        model_id: int | None,
        year_start: int,
        year_end: int,
    ) -> list[CoveredModel]:
        """Which catalog models (and years) a criterion would match.

        Platform: models with a generation on that platform in the range.
        Make + model: that model, if it was built in the range.
        Make only: every model of the make built in the range.
        """
        if platform_id is not None:
            gens = self.generations_by_platform.get(platform_id, [])
        elif model_id is not None:
            gens = self.generations_by_model.get(model_id, [])
        elif make_id is not None:
            gens = [
                g
                for mid, model in self.models.items()
                if model.make_id == make_id
                for g in self.generations_by_model.get(mid, [])
            ]
        else:
            return []

        # Merge overlapping generations of the same model into one clipped span each.
        spans: dict[int, tuple[int, int]] = {}
        for g in gens:
            if not g.overlaps(year_start, year_end):
                continue
            lo = max(g.year_start, year_start)
            hi = min(g.year_end if g.year_end is not None else year_end, year_end)
            if g.model_id in spans:
                prev_lo, prev_hi = spans[g.model_id]
                lo, hi = min(lo, prev_lo), max(hi, prev_hi)
            spans[g.model_id] = (lo, hi)

        covered = []
        for mid, (lo, hi) in spans.items():
            model = self.models[mid]
            make = self.makes[model.make_id]
            covered.append(CoveredModel(make.id, make.name, mid, model.name, lo, hi))
        return sorted(covered, key=lambda c: (c.make, c.model))
