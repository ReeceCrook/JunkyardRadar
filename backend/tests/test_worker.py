from unittest.mock import MagicMock, patch

from app.services.ingestion import IngestionResult
from app.services.matching import MatchingResult
from app.worker import tasks
from app.worker.celery_app import celery_app
from app.worker.tasks import heartbeat


def test_heartbeat_runs_directly() -> None:
    assert heartbeat() == "ok"


def test_beat_schedule_references_registered_tasks() -> None:
    celery_app.loader.import_default_modules()
    for entry in celery_app.conf.beat_schedule.values():
        assert entry["task"] in celery_app.tasks
    assert {"ingest-all-yards", "match-pending"} <= celery_app.conf.beat_schedule.keys()


def _session_returning_ids(ids: list[int]) -> MagicMock:
    session = MagicMock()
    session.__enter__.return_value.scalars.return_value = ids
    return MagicMock(return_value=MagicMock(return_value=session))


def test_ingest_all_yards_fans_out_one_task_per_active_yard() -> None:
    with (
        patch.object(tasks, "get_sessionmaker", _session_returning_ids([3, 5, 8])),
        patch.object(tasks.ingest_yard, "delay") as delay,
    ):
        assert tasks.ingest_all_yards() == 3
    assert [c.args for c in delay.call_args_list] == [(3,), (5,), (8,)]


def test_ingest_yard_task_calls_the_service_and_summarizes() -> None:
    result = IngestionResult(yard_id=7, status="succeeded", seen=10, new=2, new_vehicle_ids=[1, 2])
    with (
        patch.object(tasks, "get_sessionmaker", MagicMock()),
        patch("app.services.ingestion.ingest_yard", return_value=result) as service,
        patch.object(tasks.match_pending, "delay") as match,
    ):
        summary = tasks.ingest_yard(7)
    match.assert_called_once_with()  # a nudge: no vehicle IDs handed over
    assert service.call_args.args[1] == 7
    assert summary["status"] == "succeeded" and summary["new"] == 2
    assert summary["new_vehicle_ids"] == 2  # count only, not the list


def test_a_failed_ingestion_does_not_trigger_matching() -> None:
    result = IngestionResult(yard_id=7, status="failed", error="boom")
    with (
        patch.object(tasks, "get_sessionmaker", MagicMock()),
        patch("app.services.ingestion.ingest_yard", return_value=result),
        patch.object(tasks.match_pending, "delay") as match,
    ):
        tasks.ingest_yard(7)
    match.assert_not_called()


def test_match_pending_always_queues_the_emails() -> None:
    """Even with nothing new: emails may be waiting from an earlier outage."""
    with (
        patch.object(tasks, "get_sessionmaker", MagicMock()),
        patch("app.services.matching.match_pending", return_value=MatchingResult()),
        patch.object(tasks.send_alert_emails, "delay") as send,
    ):
        assert tasks.match_pending() == {"vehicles": 0, "parts": 0, "notifications": 0}
    send.assert_called_once_with()
