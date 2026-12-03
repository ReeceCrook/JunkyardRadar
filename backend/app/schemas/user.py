from typing import Self

from pydantic import BaseModel, Field, model_validator

from app.db.geo import meters_to_miles, point_to_latlng
from app.models.user import User

MAX_RADIUS_MILES = 500


class UserResponse(BaseModel):
    id: int
    email: str
    display_name: str | None
    home_zip: str | None
    home_lat: float | None
    home_lng: float | None
    search_radius_miles: float
    email_alerts_enabled: bool
    has_location: bool

    @classmethod
    def from_model(cls, user: User) -> Self:
        loc = point_to_latlng(user.home_location)
        return cls(
            id=user.id,
            email=user.email,
            display_name=user.display_name,
            home_zip=user.home_zip,
            home_lat=loc.lat if loc else None,
            home_lng=loc.lng if loc else None,
            search_radius_miles=round(meters_to_miles(user.search_radius_m), 1),
            email_alerts_enabled=user.email_alerts_enabled,
            has_location=loc is not None,
        )


class UserUpdate(BaseModel):
    """PATCH semantics: only fields that are sent are changed."""

    display_name: str | None = Field(default=None, max_length=80)
    email_alerts_enabled: bool | None = None


class LocationUpdate(BaseModel):
    """Set home location by ZIP *or* by coordinates (e.g. from the browser's geolocation)."""

    zip: str | None = Field(default=None, pattern=r"^\d{5}$")
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    # ge=1: fractions of a mile would round to 0 m and violate the DB's CHECK (radius > 0).
    radius_miles: float = Field(ge=1, le=MAX_RADIUS_MILES)

    @model_validator(mode="after")
    def _exactly_one_source(self) -> Self:
        has_zip = self.zip is not None
        has_coords = self.lat is not None and self.lng is not None
        if (self.lat is None) != (self.lng is None):
            raise ValueError("lat and lng must be provided together")
        if has_zip == has_coords:
            raise ValueError("provide either zip or lat/lng, not both")
        return self
