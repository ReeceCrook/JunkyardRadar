"""Health endpoints.

- `/health` is *liveness*: the process is up. It never touches dependencies, so a
  database outage doesn't make an orchestrator restart healthy API containers.
- `/health/ready` is *readiness*: can we actually serve traffic (db + redis reachable)?
"""

from collections.abc import Callable
from typing import Literal

import redis
from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import get_engine

router = APIRouter(tags=["health"])

Check = Callable[[], None]


class HealthResponse(BaseModel):
    status: Literal["ok"]


class ReadinessResponse(BaseModel):
    status: Literal["ok", "degraded"]
    checks: dict[str, Literal["ok", "error"]]


def check_database() -> None:
    with get_engine().connect() as conn:
        conn.execute(text("SELECT 1"))


def check_redis() -> None:
    client = redis.Redis.from_url(get_settings().redis_url, socket_connect_timeout=2)
    try:
        client.ping()
    finally:
        client.close()


def get_readiness_checks() -> dict[str, Check]:
    """Dependency so tests can swap in fake checks without real services."""
    return {"database": check_database, "redis": check_redis}


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    responses={503: {"model": ReadinessResponse}},
)
def readiness(
    response: Response,
    checks: dict[str, Check] = Depends(get_readiness_checks),
) -> ReadinessResponse:
    results: dict[str, Literal["ok", "error"]] = {}
    for name, check in checks.items():
        try:
            check()
            results[name] = "ok"
        except Exception:
            results[name] = "error"

    healthy = all(v == "ok" for v in results.values())
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(status="ok" if healthy else "degraded", checks=results)
