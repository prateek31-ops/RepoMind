"""Operator-only round trip. No unauthenticated task submission endpoint."""

from time import monotonic, sleep
from uuid import UUID, uuid4

from sqlalchemy import Engine, func, select, update
from sqlalchemy.orm import Session

from repomind.database import WorkerProbe, open_engine
from repomind.worker import settings, verify_worker


def run_probe(engine: Engine, timeout: float = 20) -> UUID:
    identifier = uuid4()
    with Session(engine) as session, session.begin():
        session.add(WorkerProbe(id=identifier, state="queued"))
    try:
        verify_worker.apply_async(
            args=(str(identifier),), task_id=str(identifier), expires=timeout
        )
        deadline = monotonic() + timeout
        while monotonic() < deadline:
            with Session(engine) as session:
                state = session.scalar(
                    select(WorkerProbe.state).where(WorkerProbe.id == identifier)
                )
            if state == "succeeded":
                return identifier
            sleep(0.25)
        raise TimeoutError("Worker probe timed out")
    finally:
        with Session(engine) as session, session.begin():
            session.execute(
                update(WorkerProbe)
                .where(
                    WorkerProbe.id == identifier,
                    WorkerProbe.state.in_(["queued", "running"]),
                )
                .values(state="failed", finished_at=func.now())
            )


if __name__ == "__main__":
    engine = open_engine(settings)
    try:
        print(f"Worker probe succeeded: {run_probe(engine)}")
    except Exception as error:
        raise SystemExit(f"Worker probe failed ({type(error).__name__})") from None
    finally:
        engine.dispose()
