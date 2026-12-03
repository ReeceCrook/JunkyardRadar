"""Developer conveniences. Only mounted when ENV=dev (see router.py)."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.models.yard import Yard
from app.schemas.yard import IngestionResultOut
from app.services import ingestion

router = APIRouter(prefix="/admin", tags=["admin (dev only)"])


@router.post("/yards/{slug}/ingest")
def ingest_yard_now(
    slug: str, _user: CurrentUser, db: DbSession, force: bool = False
) -> IngestionResultOut:
    """Run ingestion for one yard now. `force` applies the feed even if a safety guard
    trips (e.g. the yard really did clear out half its lot)."""
    yard_id = db.scalar(select(Yard.id).where(Yard.slug == slug))
    if yard_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Yard not found")
    return IngestionResultOut.from_result(ingestion.ingest_yard(db, yard_id, force=force))
