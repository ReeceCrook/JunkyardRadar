from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.health import Check, get_readiness_checks


def _ok() -> None:
    return None


def _fail() -> None:
    raise ConnectionError("down")


def test_liveness(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_readiness_all_ok(app: FastAPI, client: TestClient) -> None:
    checks: dict[str, Check] = {"database": _ok, "redis": _ok}
    app.dependency_overrides[get_readiness_checks] = lambda: checks
    resp = client.get("/api/v1/health/ready")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "checks": {"database": "ok", "redis": "ok"}}


def test_readiness_reports_failing_dependency(app: FastAPI, client: TestClient) -> None:
    checks: dict[str, Check] = {"database": _ok, "redis": _fail}
    app.dependency_overrides[get_readiness_checks] = lambda: checks
    resp = client.get("/api/v1/health/ready")
    assert resp.status_code == 503
    assert resp.json() == {"status": "degraded", "checks": {"database": "ok", "redis": "error"}}


def test_openapi_has_stable_operation_ids(client: TestClient) -> None:
    schema = client.get("/api/v1/openapi.json").json()
    assert schema["paths"]["/api/v1/health"]["get"]["operationId"] == "health"
