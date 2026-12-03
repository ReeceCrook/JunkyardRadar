"""Celery tasks. Keep these thin: open a session, call a service function, return.

Business logic lives in `app.services` so it can be tested without Celery.
"""

import logging
from dataclasses import asdict
from typing import Any

from sqlalchemy import select

from app.db.session import get_sessionmaker
from app.models.yard import Yard
from app.services import ingestion
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="app.worker.tasks.heartbeat")
def heartbeat() -> str:
    """Proves worker + beat are wired up end to end."""
    logger.info("heartbeat")
    return "ok"


@celery_app.task(name="app.worker.tasks.ingest_all_yards")
def ingest_all_yards() -> int:
    """Fan out: one `ingest_yard` task per active yard, so yards ingest in parallel and one
    slow or failing source can't hold up the others."""
    with get_sessionmaker()() as db:
        yard_ids = list(db.scalars(select(Yard.id).where(Yard.is_active).order_by(Yard.id)))
    for yard_id in yard_ids:
        ingest_yard.delay(yard_id)
    return len(yard_ids)


@celery_app.task(name="app.worker.tasks.ingest_yard")
def ingest_yard(yard_id: int) -> dict[str, Any]:
    with get_sessionmaker()() as db:
        result = ingestion.ingest_yard(db, yard_id)
    # M5: when result.new_vehicle_ids is non-empty, enqueue matching for them here.
    summary = asdict(result)
    summary["new_vehicle_ids"] = len(result.new_vehicle_ids)  # keep the result payload small
    return summary
