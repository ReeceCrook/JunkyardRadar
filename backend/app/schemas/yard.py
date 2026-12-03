from datetime import date, datetime
from typing import Literal, Self

from pydantic import BaseModel

from app.db.geo import meters_to_miles, point_to_latlng
from app.models.yard import YardVehicle
from app.services.ingestion import IngestionResult
from app.services.yards import YardWithStats


class YardSummary(BaseModel):
    id: int
    slug: str
    name: str
    city: str
    state: str
    lat: float
    lng: float
    distance_miles: float | None
    active_vehicle_count: int
    last_ingested_at: datetime | None

    @classmethod
    def from_stats(cls, s: YardWithStats) -> Self:
        loc = point_to_latlng(s.yard.location)
        assert loc is not None  # location is NOT NULL
        return cls(
            id=s.yard.id,
            slug=s.yard.slug,
            name=s.yard.name,
            city=s.yard.city,
            state=s.yard.state,
            lat=loc.lat,
            lng=loc.lng,
            distance_miles=round(meters_to_miles(s.distance_m), 1)
            if s.distance_m is not None
            else None,
            active_vehicle_count=s.active_vehicle_count,
            last_ingested_at=s.yard.last_ingested_at,
        )


class YardDetail(YardSummary):
    address: str
    postal_code: str

    @classmethod
    def from_stats(cls, s: YardWithStats) -> Self:
        base = YardSummary.from_stats(s).model_dump()
        return cls(**base, address=s.yard.address, postal_code=s.yard.postal_code)


class YardVehicleOut(BaseModel):
    id: int
    external_id: str
    year: int
    make: str | None  # catalog name when resolved…
    model: str | None
    raw_make: str  # …and always the yard's own text
    raw_model: str
    body_style: str | None
    color: str | None
    row: str | None
    stall: str | None
    vin: str | None
    photo_url: str | None
    arrived_on: date | None
    first_seen_at: datetime
    removed_at: datetime | None

    @classmethod
    def from_model(cls, v: YardVehicle) -> Self:
        return cls(
            id=v.id,
            external_id=v.external_id,
            year=v.year,
            make=v.make.name if v.make else None,
            model=v.model.name if v.model else None,
            raw_make=v.raw_make,
            raw_model=v.raw_model,
            body_style=v.body_style.name if v.body_style else None,
            color=v.color,
            row=v.row_label,
            stall=v.stall,
            vin=v.vin,
            photo_url=v.photo_url,
            arrived_on=v.arrived_on,
            first_seen_at=v.first_seen_at,
            removed_at=v.removed_at,
        )


class YardVehiclePage(BaseModel):
    items: list[YardVehicleOut]
    total: int
    limit: int
    offset: int


class IngestionResultOut(BaseModel):
    yard_id: int
    status: Literal["succeeded", "failed", "skipped"]
    run_id: int | None
    seen: int
    new: int
    removed: int
    unresolved: int
    error: str | None
    warning: str | None

    @classmethod
    def from_result(cls, r: IngestionResult) -> Self:
        return cls(
            yard_id=r.yard_id,
            status=r.status,
            run_id=r.run_id,
            seen=r.seen,
            new=r.new,
            removed=r.removed,
            unresolved=r.unresolved,
            error=r.error,
            warning=r.warning,
        )
