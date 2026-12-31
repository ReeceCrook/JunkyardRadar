from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.match import MatchOut, MatchPage, MatchSummary, SeenIn
from app.services import matches as match_service
from app.services.matches import MatchFilters

router = APIRouter(prefix="/matches", tags=["matches"])


@router.get("")
def list_matches(
    user: CurrentUser,
    db: DbSession,
    wanted_part_id: int | None = None,
    yard: Annotated[str | None, Query(description="Yard slug")] = None,
    include_departed: Annotated[
        bool, Query(description="Also list cars that have left the yard")
    ] = False,
    several: Annotated[
        bool,
        Query(description="Only cars that could supply several wanted parts, most parts first"),
    ] = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> MatchPage:
    """Cars that suit the user's active wanted parts, newest arrivals first by default."""
    filters = MatchFilters(wanted_part_id, yard, include_departed, several)
    items, total = match_service.list_matches(db, user, filters, limit=limit, offset=offset)
    return MatchPage(
        items=[MatchOut.from_match(m) for m in items], total=total, limit=limit, offset=offset
    )


@router.get("/summary")
def get_match_summary(user: CurrentUser, db: DbSession) -> MatchSummary:
    return MatchSummary.from_counts(match_service.count_by_yard(db, user))


@router.post("/seen", status_code=status.HTTP_204_NO_CONTENT)
def mark_matches_seen(body: SeenIn, user: CurrentUser, db: DbSession) -> None:
    """These cars have been shown to the user, so they no longer count as new."""
    match_service.mark_seen(db, user, body.ids)
