"""Celery application and Beat schedule.

Run the worker:  celery -A app.worker.celery_app worker -l info
Run beat:        celery -A app.worker.celery_app beat -l info
"""

from celery import Celery

from app.core.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()
configure_logging()

celery_app = Celery(
    "junkyard_radar",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.worker.tasks"],
)

celery_app.conf.update(
    task_acks_late=True,  # re-deliver a task if the worker dies mid-run; tasks must be idempotent
    worker_prefetch_multiplier=1,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    result_expires=3600,
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        "heartbeat": {"task": "app.worker.tasks.heartbeat", "schedule": 300.0},
        "ingest-all-yards": {
            "task": "app.worker.tasks.ingest_all_yards",
            "schedule": float(settings.ingest_interval_seconds),
            # If beat fell behind, don't queue a backlog of stale runs.
            "options": {"expires": settings.ingest_interval_seconds},
        },
        # Safety net: picks up anything a crash or a lost message left unmatched or unsent.
        "match-pending": {
            "task": "app.worker.tasks.match_pending",
            "schedule": float(settings.alert_interval_seconds),
            "options": {"expires": settings.alert_interval_seconds},
        },
    },
)
