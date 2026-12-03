"""Celery application and Beat schedule.

Run the worker:  celery -A app.worker.celery_app worker -l info
Run beat:        celery -A app.worker.celery_app beat -l info
"""

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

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
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        # Real schedules (ingestion, matching) arrive in M3/M5.
        "heartbeat": {"task": "app.worker.tasks.heartbeat", "schedule": 300.0},
    },
)
