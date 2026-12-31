from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.geo import LatLng, make_point, miles_to_meters, point_to_latlng
from app.models.user import User
from app.models.wanted import WantedPart
from app.models.zip_code import ZipCode
from app.services import matching


class UnknownZipError(Exception):
    pass


def lookup_zip(db: Session, zip_code: str) -> LatLng:
    row = db.scalar(select(ZipCode).where(ZipCode.zip == zip_code))
    loc = point_to_latlng(row.location) if row else None
    if loc is None:
        raise UnknownZipError(zip_code)
    return loc


def set_location(
    db: Session,
    user: User,
    *,
    radius_miles: float,
    zip_code: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
) -> User:
    if zip_code is not None:
        loc = lookup_zip(db, zip_code)
    elif lat is not None and lng is not None:
        loc = LatLng(lat=lat, lng=lng)
    else:
        raise ValueError("zip_code or lat/lng required")

    user.home_zip = zip_code  # cleared when coordinates are used directly
    user.home_location = make_point(loc.lat, loc.lng)
    user.search_radius_m = miles_to_meters(radius_miles)
    db.flush()
    # Different yards may now be in range, for every part.
    matching.request_rematch(db, WantedPart.user_id == user.id)
    db.commit()
    matching.match_user_parts_now(db, user.id)
    db.refresh(user)  # reload the stored geography (WKB) for the response
    return user


def update_profile(
    db: Session,
    user: User,
    *,
    display_name: str | None = None,
    email_alerts_enabled: bool | None = None,
    fields_set: set[str],
) -> User:
    # `fields_set` distinguishes "not sent" from "sent as null" (to clear display_name).
    if "display_name" in fields_set:
        user.display_name = display_name
    if "email_alerts_enabled" in fields_set and email_alerts_enabled is not None:
        user.email_alerts_enabled = email_alerts_enabled
    db.commit()
    return user
