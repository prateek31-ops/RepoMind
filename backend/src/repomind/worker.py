from uuid import UUID

from celery import Celery
from celery.signals import setup_logging
from opentelemetry import trace
from sqlalchemy import func, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from repomind.config import Settings
from repomind.database import WorkerProbe, open_engine
from repomind.ingestion import execute
from repomind.observability import configure_logs, logger


def setup_worker_logging(**kwargs: object) -> None:
    configure_logs()


setup_logging.connect(setup_worker_logging)
settings = Settings()
app = Celery("repomind", broker=settings.broker_url)
app.conf.update(
    worker_concurrency=settings.worker_concurrency,
    worker_prefetch_multiplier=1,
    task_serializer="json",
    accept_content=["json"],
    task_ignore_result=True,
    task_acks_late=True,
    task_soft_time_limit=10,
    task_time_limit=15,
    broker_connection_retry_on_startup=True,
    broker_connection_max_retries=5,
    broker_transport_options={
        "visibility_timeout": 60,
        "socket_connect_timeout": 2,
        "socket_timeout": 3,
        "max_retries": 2,
    },
    task_publish_retry_policy={
        "max_retries": 2,
        "interval_start": 0.2,
        "interval_max": 1,
    },
)


def process_probe(session: Session, probe_id: UUID) -> None:
    with session.begin():
        row = session.get(WorkerProbe, probe_id, with_for_update=True)
        if row is None or row.state not in ("queued", "running"):
            return
        row.state = "running"
    with session.begin():
        session.execute(
            update(WorkerProbe)
            .where(WorkerProbe.id == probe_id, WorkerProbe.state == "running")
            .values(state="succeeded", finished_at=func.now())
        )


@app.task(
    name="repomind.ingest",
    soft_time_limit=settings.ingestion_seconds,
    time_limit=settings.ingestion_seconds + 5,
)
def ingest(identifier: str) -> None:
    engine = open_engine(settings)
    try:
        execute(engine, settings, UUID(identifier))
    finally:
        engine.dispose()


@app.task(
    name="repomind.probe",
    autoretry_for=(OperationalError,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=2,
)
def verify_worker(identifier: str) -> None:
    probe_id = UUID(identifier)
    engine = open_engine(settings)
    try:
        with (
            trace.get_tracer(__name__).start_as_current_span(
                "worker.probe", record_exception=False, set_status_on_exception=False
            ),
            Session(engine) as session,
        ):
            process_probe(session, probe_id)
            logger.info(
                "probe", extra={"event": "probe_handled", "probe_id": str(probe_id)}
            )
    finally:
        engine.dispose()
