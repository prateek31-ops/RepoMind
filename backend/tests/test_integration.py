from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from repomind.api import create_app
from repomind.config import Settings
from repomind.database import WorkerProbe, open_engine

pytestmark = pytest.mark.integration


@pytest.fixture
def engine() -> Iterator[Engine]:
    db = open_engine(Settings())
    try:
        yield db
    finally:
        db.dispose()


def test_schema_and_runtime_grants(engine: Engine) -> None:
    with engine.connect() as conn:
        assert (
            conn.scalar(text("SELECT version_num FROM alembic_version"))
            == "0007_embedding_attempts"
        )
        assert conn.scalar(
            text("SELECT to_regclass('public.worker_probes') IS NOT NULL")
        )
        assert (
            conn.scalar(
                text("SELECT extversion FROM pg_extension WHERE extname='vector'")
            )
            == "1.0.0"
        )
        assert conn.scalar(
            text("SELECT '[1,2]'::vector <=> '[-2,1]'::vector")
        ) == pytest.approx(1.0)
        assert conn.scalar(text("SELECT current_user")) == "repomind_app"
        assert (
            conn.scalar(text("SELECT has_schema_privilege('public','CREATE')")) is False
        )
        assert (
            conn.scalar(text("SELECT has_table_privilege('alembic_version','UPDATE')"))
            is False
        )


@pytest.mark.parametrize("invalid_state", ["bogus", "succeeded"])
def test_state_constraints(engine: Engine, invalid_state: str) -> None:
    with Session(engine) as session, pytest.raises(IntegrityError):
        session.add(WorkerProbe(id=uuid4(), state=invalid_state))
        session.flush()


def test_real_connections() -> None:
    with TestClient(create_app()) as client:
        assert client.get("/health/ready").status_code == 200
        summary = client.get("/api/v1/status").json()
        assert all(
            summary[key] is True
            for key in ("database", "schema_current", "vector", "redis")
        )


def test_wrong_migration_revision_is_not_ready(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("repomind.health.REVISION", "missing_revision")
    with TestClient(create_app()) as client:
        assert client.get("/health/live").status_code == 200
        assert client.get("/health/ready").status_code == 503
        assert client.get("/api/v1/status").json()["schema_current"] is False


def test_publish_failure_and_late_delivery(
    engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    from repomind import probe
    from repomind.worker import process_probe, verify_worker

    def unavailable(**kwargs: object) -> None:
        raise ConnectionError("broker offline")

    identifier = uuid4()
    monkeypatch.setattr(probe, "uuid4", lambda: identifier)
    monkeypatch.setattr(verify_worker, "apply_async", unavailable)
    with pytest.raises(ConnectionError):
        probe.run_probe(engine)
    with Session(engine) as session:
        process_probe(session, identifier)
        row = session.get(WorkerProbe, identifier)
        assert row and row.state == "failed" and row.finished_at


def test_worker_and_duplicate_delivery(engine: Engine) -> None:
    from repomind.probe import run_probe
    from repomind.worker import process_probe

    identifier = run_probe(engine)
    with Session(engine) as session:
        probe = session.get(WorkerProbe, identifier)
        assert probe and probe.state == "succeeded" and probe.finished_at
        finished_at = probe.finished_at
    with Session(engine) as session:
        process_probe(session, identifier)
        row = session.get(WorkerProbe, identifier)
        assert row and row.finished_at == finished_at
