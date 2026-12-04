from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import CurrentUser, DbSession
from app.db.geo import miles_to_meters
from app.schemas.user import MAX_RADIUS_MILES
from app.schemas.yard import YardDetail, YardSummary, YardVehicleOut, YardVehiclePage
from app.services import yards as yard_service
from app.services.yards import VehicleFilters

router = APIRouter(prefix="/yards", tags=["yards"])


@router.get(
    "",
    responses={409: {"description": "The user hasn't set a home location yet"}},
)
def list_yards(
    user: CurrentUser,
    db: DbSession,
    radius_miles: Annotated[
        float | None,
        Query(ge=1, le=MAX_RADIUS_MILES, description="Defaults to the user's search radius"),
    ] = None,
) -> list[YardSummary]:
    """Yards within the radius of the user's home, nearest first."""
    if user.home_location is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Set your home location first")
    radius_m = miles_to_meters(radius_miles) if radius_miles else user.search_radius_m
    return [
        YardSummary.from_stats(s) for s in yard_service.yards_near(db, user.home_location, radius_m)
    ]


@router.get("/{slug}", responses={404: {"description": "No such yard"}})
def get_yard(slug: str, user: CurrentUser, db: DbSession) -> YardDetail:
    stats = yard_service.get_yard(db, slug, user.home_location)
    if stats is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Yard not found")
    return YardDetail.from_stats(stats)


@router.get("/{slug}/vehicles", responses={404: {"description": "No such yard"}})
def list_yard_vehicles(
    slug: str,
    user: CurrentUser,
    db: DbSession,
    make_id: int | None = None,
    model_id: int | None = None,
    year_min: Annotated[int | None, Query(ge=1900, le=2100)] = None,
    year_max: Annotated[int | None, Query(ge=1900, le=2100)] = None,
    include_removed: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> YardVehiclePage:
    stats = yard_service.get_yard(db, slug, None)
    if stats is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Yard not found")
    filters = VehicleFilters(make_id, model_id, year_min, year_max, include_removed)
    items, total = yard_service.list_vehicles(
        db, stats.yard.id, filters, limit=limit, offset=offset
    )
    return YardVehiclePage(
        items=[YardVehicleOut.from_model(v) for v in items], total=total, limit=limit, offset=offset
    )
