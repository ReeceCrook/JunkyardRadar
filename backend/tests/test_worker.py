from app.worker.celery_app import celery_app
from app.worker.tasks import heartbeat


def test_heartbeat_runs_directly() -> None:
    assert heartbeat() == "ok"


def test_beat_schedule_references_registered_tasks() -> None:
    celery_app.loader.import_default_modules()
    for entry in celery_app.conf.beat_schedule.values():
        assert entry["task"] in celery_app.tasks
