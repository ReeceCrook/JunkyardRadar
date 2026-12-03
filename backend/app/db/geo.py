"""Helpers for PostGIS geography points.

Convention: we store `geography(Point, 4326)`. WKT/PostGIS order is (longitude latitude),
the opposite of how humans say it. These helpers are the only place that ordering
appears, so the rest of the code deals in (lat, lng).
"""

from dataclasses import dataclass

from geoalchemy2 import Geography, WKBElement, WKTElement
from geoalchemy2.shape import to_shape
from shapely.geometry import Point

SRID = 4326
METERS_PER_MILE = 1609.344


def GeoPoint() -> Geography:  # noqa: N802  (reads like a type in model definitions)
    return Geography(geometry_type="POINT", srid=SRID, spatial_index=False)


@dataclass(frozen=True, slots=True)
class LatLng:
    lat: float
    lng: float


def make_point(lat: float, lng: float) -> WKTElement:
    return WKTElement(f"POINT({lng} {lat})", srid=SRID)


def point_to_latlng(value: WKBElement | WKTElement | None) -> LatLng | None:
    if value is None:
        return None
    shape = to_shape(value)
    if not isinstance(shape, Point):
        raise TypeError(f"expected a Point, got {shape.geom_type}")
    return LatLng(lat=shape.y, lng=shape.x)


def miles_to_meters(miles: float) -> int:
    return round(miles * METERS_PER_MILE)


def meters_to_miles(meters: float) -> float:
    return meters / METERS_PER_MILE
