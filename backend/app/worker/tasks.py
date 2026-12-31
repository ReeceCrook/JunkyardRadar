"""Celery tasks. Keep these thin: open a session, call a service function, return.

Business logic lives in `app.services` so it can be tested without Celery.
"""

import logging
from dataclasses import asdict
from typing import Any

from sqlalchemy import select

from app.db.session import get_sessionmaker
from app.models.yard import Yard
from app.services import alerts, ingestion, matching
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
    # Don't hand result.new_vehicle_ids to matching. Ingestion has already committed, and
    # with acks_late a crash here means redelivery, which sees no "new" cars, so those IDs
    # would be lost. Matching works from `matched_at IS NULL`; this only makes it run sooner.
    if result.status == "succeeded":
        match_pending.delay()
    summary = asdict(result)
    summary["new_vehicle_ids"] = len(result.new_vehicle_ids)  # keep the result payload small
    return summary


@celery_app.task(name="app.worker.tasks.match_pending")
def match_pending() -> dict[str, int]:
    """Match every unmatched car and wanted part, then queue the emails."""
    with get_sessionmaker()() as db:
        result = matching.match_pending(db)
    # Always, not just when something matched: emails may be waiting from an earlier failure.
    send_alert_emails.delay()
    return asdict(result)


@celery_app.task(name="app.worker.tasks.send_alert_emails")
def send_alert_emails() -> dict[str, int]:
    with get_sessionmaker()() as db:
        return asdict(alerts.send_pending(db))
