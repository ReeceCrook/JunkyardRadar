"""Celery tasks. Keep these thin: parse args, call a service function, return.

Business logic lives in `app.services` so it can be tested without Celery.
"""

import logging

from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="app.worker.tasks.heartbeat")
def heartbeat() -> str:
    """Proves worker + beat are wired up end to end."""
    logger.info("heartbeat")
    return "ok"
