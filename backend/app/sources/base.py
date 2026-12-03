"""The inventory source interface.

An adapter's only job is to fetch one yard's *current* inventory and translate it into
`SourceVehicle`s with the source's own raw strings. Everything else (resolving names to
catalog IDs, detecting arrivals and departures, idempotency, safety guards) happens once,
centrally, in `app.services.ingestion`. That keeps each future real adapter small, and
they all behave identically.

Adapters must be:
- **Read-only and side-effect free:** fetch is safe to call repeatedly.
- **Complete:** return the whole current inventory, or raise. A partial list would look
  like mass removals; ingestion has guards against that, but adapters shouldn't rely on them.
"""

from datetime import date, datetime
from typing import Any, ClassVar, Protocol

from pydantic import BaseModel, ConfigDict, Field


class SourceVehicle(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    external_id: str = Field(min_length=1, max_length=80, description="Source's stock number")
    year: int = Field(ge=1900, le=2100)
    make: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=120)
    body: str | None = Field(default=None, max_length=80)
    engine: str | None = Field(default=None, max_length=80)
    color: str | None = Field(default=None, max_length=40)
    vin: str | None = Field(default=None, max_length=17)
    row: str | None = Field(default=None, max_length=20)
    stall: str | None = Field(default=None, max_length=20)
    arrived_on: date | None = None
    photo_url: str | None = None


class SourceError(Exception):
    """Raise for any failure to get a complete inventory (network, parse, auth…)."""


class InventorySource(Protocol):
    #: The `yards.source_type` value that selects this adapter.
    source_type: ClassVar[str]

    def __init__(self, config: dict[str, Any]) -> None: ...

    def fetch(self, now: datetime) -> list[SourceVehicle]:
        """Return the yard's complete current inventory.

        `now` is passed in, rather than read from the clock, so tests and the fake adapter
        can be driven through time deterministically. Real adapters can ignore it.
        """
        ...
