"""FakeYardAdapter: realistic simulated inventory, so the whole pipeline works end to end
without touching any real yard's website.

How it works (stateless and deterministic)
------------------------------------------
Each yard has a `seed`. Vehicle number i arrives during slot i, at
`epoch + i / arrivals_per_day` days plus jitter, and stays a random 3–10 weeks. Everything
about vehicle i (arrival, stay, year/make/model, row) comes from `Random(f"{seed}:{i}")`,
so vehicle i is identical on every call, in every process, forever.

The yard's inventory at time T is simply "vehicles that have arrived and not yet left".
No database or stored state is needed, and tests can jump to any moment and get exactly
the same answer. Advancing T makes cars arrive and others leave (get crushed), which is
precisely what ingestion has to detect.

Config (`yards.source_config`):
    seed              str    required. Different seeds give different yards.
    arrivals_per_day  float  default 6. Inventory settles near arrivals × mean stay (~290).
    stay_days         [int, int]  default [21, 70].
    epoch             ISO date    default 2025-01-01. The yard "opens" here.
    stock_prefix      str    default "FY". Prefix for stock numbers.

The fake never invents VINs or photo URLs: a random but valid-looking VIN could belong to
a real car.
"""

import bisect
import itertools
import math
import random
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from functools import cached_property, lru_cache
from pathlib import Path
from typing import Annotated, Any, ClassVar

import yaml
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from app.sources.base import SourceError, SourceVehicle

INVENTORY_PATH = Path(__file__).with_name("inventory.yaml")

Str = Annotated[str, BeforeValidator(str)]  # YAML reads `300` and `510` as ints


class InventoryEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    make: list[Str] = Field(min_length=1)
    model: list[Str] = Field(min_length=1)
    years: tuple[int, int]
    weight: float = Field(gt=0)
    bodies: list[str] = Field(min_length=1)
    unresolvable: bool = False


class InventoryData(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    vehicles: list[InventoryEntry]
    colors: list[str]


@lru_cache
def load_inventory_data(path: Path = INVENTORY_PATH) -> InventoryData:
    with path.open(encoding="utf-8") as f:
        return InventoryData.model_validate(yaml.safe_load(f))


class FakeYardConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    seed: str = Field(min_length=1)
    arrivals_per_day: float = Field(default=6.0, gt=0, le=200)
    stay_days: tuple[int, int] = (21, 70)
    epoch: date = date(2025, 1, 1)
    stock_prefix: str = Field(default="FY", max_length=10)

    @model_validator(mode="after")
    def _stay_ordered(self) -> "FakeYardConfig":
        lo, hi = self.stay_days
        if not 0 < lo <= hi:
            raise ValueError("stay_days must be [min, max] with 0 < min <= max")
        return self


@dataclass(frozen=True, slots=True)
class _Simulated:
    arrival_day: float  # days since epoch
    leave_day: float
    vehicle: SourceVehicle


# Row numbers grouped like a real yard lays them out: domestic makes in their own sections.
_ROW_RANGES: dict[str, tuple[int, int]] = {
    "GM": (1, 18),
    "FORD": (19, 30),
    "MOPAR": (31, 40),
    "IMPORT": (41, 60),
}
_MAKE_GROUP = {
    **dict.fromkeys(["CHEVROLET", "CHEVY", "CHEV", "PONTIAC", "PONT", "OLDSMOBILE", "OLDS",
                     "BUICK", "GMC", "CADILLAC", "SATURN"], "GM"),
    **dict.fromkeys(["FORD", "MERCURY", "MERC", "LINCOLN"], "FORD"),
    **dict.fromkeys(["DODGE", "PLYMOUTH", "PLYM", "CHRYSLER", "JEEP", "AMC",
                     "AMERICAN MOTORS"], "MOPAR"),
}  # fmt: skip


class FakeYardAdapter:
    source_type: ClassVar[str] = "fake"

    def __init__(self, config: dict[str, Any]) -> None:
        try:
            self.config = FakeYardConfig.model_validate(config)
        except ValueError as exc:
            raise SourceError(f"invalid fake yard config: {exc}") from exc
        self.data = load_inventory_data()
        self._cum_weights = list(itertools.accumulate(e.weight for e in self.data.vehicles))

    @cached_property
    def _epoch(self) -> datetime:
        return datetime.combine(self.config.epoch, datetime.min.time(), tzinfo=UTC)

    def fetch(self, now: datetime) -> list[SourceVehicle]:
        day = (now - self._epoch).total_seconds() / 86_400
        if day < 0:
            return []
        slot = 1 / self.config.arrivals_per_day
        max_stay = self.config.stay_days[1]
        # Only slots that could still be in the yard need generating.
        first = max(0, math.floor((day - max_stay) / slot) - 1)
        last = math.floor(day / slot)
        return [
            sim.vehicle
            for i in range(first, last + 1)
            if (sim := self._simulate(i)).arrival_day <= day < sim.leave_day
        ]

    def _simulate(self, i: int) -> _Simulated:
        cfg = self.config
        rng = random.Random(f"{cfg.seed}:{i}")
        slot = 1 / cfg.arrivals_per_day
        arrival = i * slot + rng.random() * slot
        leave = arrival + rng.uniform(*cfg.stay_days)

        entry = self.data.vehicles[
            bisect.bisect_left(self._cum_weights, rng.random() * self._cum_weights[-1])
        ]
        make = rng.choice(entry.make)
        lo, hi = _ROW_RANGES[_MAKE_GROUP.get(make, "IMPORT")]

        vehicle = SourceVehicle(
            external_id=f"{cfg.stock_prefix}-{i:06d}",
            year=rng.randint(*entry.years),
            make=make,
            model=rng.choice(entry.model),
            # Real feeds are inconsistent about body style; include it ~60% of the time.
            body=rng.choice(entry.bodies) if rng.random() < 0.6 else None,
            color=rng.choice(self.data.colors),
            row=str(rng.randint(lo, hi)),
            stall=str(rng.randint(1, 40)),
            arrived_on=(self._epoch + timedelta(days=arrival)).date(),
        )
        return _Simulated(arrival, leave, vehicle)
