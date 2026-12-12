import logging
from collections.abc import Iterator
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from repomind.api import create_app, get_status
from repomind.config import Settings
from repomind.health import ServiceStatus
from repomind.observability import SafeFormatter

CANARY = "synthetic-test-only-password!"


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    monkeypatch.setenv("RM_DB_PASSWORD", CANARY)
    monkeypatch.setenv("RM_REDIS_PASSWORD", CANARY)
    monkeypatch.setenv("RM_CORS_ORIGINS", '["http://localhost:5173"]')
    return Settings()


def test_missing_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RM_DB_PASSWORD", raising=False)
    with pytest.raises(ValidationError):
        Settings()


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("RM_CORS_ORIGINS", '["https://*.test"]'),
        ("RM_CORS_ORIGINS", '["http://example.org/path"]'),
        ("RM_DB_PASSWORD", "short"),
        ("RM_DB_USER", "postgres"),
        ("RM_WORKER_CONCURRENCY", "0"),
        ("RM_REDIS_PORT", "65536"),
    ],
)
def test_reject_unsafe_config(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, key: str, value: str
) -> None:
    monkeypatch.setenv(key, value)
    with pytest.raises(ValidationError) as result:
        Settings()
    assert CANARY not in str(result.value)


def test_logging_uses_allowlist(settings: Settings) -> None:
    assert CANARY not in repr(settings)
    assert CANARY not in str(settings.database_url)
    record = logging.makeLogRecord(
        {
            "name": "repomind",
            "msg": settings.broker_url,
            "event": "request",
            "body": CANARY,
        }
    )
    line = SafeFormatter().format(record)
    assert "request" in line and "synthetic" not in line


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    app = create_app(settings)
    app.dependency_overrides[get_status] = lambda: ServiceStatus()
    with TestClient(app) as client:
        yield client


def test_liveness_during_outage(client: TestClient) -> None:
    request_id = str(uuid4())
    live = client.get("/health/live", headers={"X-Request-ID": request_id})
    assert live.json() == {"status": "alive"}
    assert live.headers["X-Request-ID"] == request_id
    response = client.get("/health/ready", headers={"X-Request-ID": CANARY})
    assert response.status_code == 503
    assert response.headers["content-type"] == "application/problem+json"
    assert response.headers["retry-after"] == "5"
    assert response.json()["request_id"] == str(UUID(response.headers["X-Request-ID"]))
    assert CANARY not in response.text
    assert client.get("/api/v1/status").json()["database"] is False


def test_cors_and_openapi(client: TestClient) -> None:
    allowed = "http://localhost:5173"
    assert (
        client.get("/health/live", headers={"Origin": allowed}).headers[
            "access-control-allow-origin"
        ]
        == allowed
    )
    response = client.get("/health/live", headers={"Origin": "https://outside.test"})
    assert "access-control-allow-origin" not in response.headers
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/v1/status" in paths
    assert (
        "application/problem+json"
        in paths["/health/ready"]["get"]["responses"]["503"]["content"]
    )
    assert client.post("/api/v1/status").status_code == 405
    assert client.get("/absent").json()["code"] == "not_found"


def test_sanitized_errors(settings: Settings) -> None:
    app = create_app(settings)

    @app.get("/fail/{value}")
    def fail(value: int) -> None:
        raise RuntimeError(CANARY)

    with TestClient(app, raise_server_exceptions=False) as client:
        for path, expected in [(CANARY, 422), ("1", 500)]:
            response = client.get(f"/fail/{path}")
            assert response.status_code == expected
            assert CANARY not in response.text
            assert response.json()["request_id"] == response.headers["X-Request-ID"]
