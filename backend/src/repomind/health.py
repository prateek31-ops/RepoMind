from datetime import datetime
from typing import Literal

from pydantic import BaseModel
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from repomind.database import WorkerProbe

REVISION = "0007_embedding_attempts"


class ProbeStatus(BaseModel):
    state: Literal["queued", "running", "succeeded", "failed"]
    queued_at: datetime
    finished_at: datetime | None


class ServiceStatus(BaseModel):
    database: bool = False
    schema_current: bool = False
    vector: bool = False
    redis: bool = False
    last_probe: ProbeStatus | None = None

    @property
    def ready(self) -> bool:
        return self.database and self.schema_current and self.vector and self.redis


def inspect_services(session: Session, broker: Redis) -> ServiceStatus:
    status = ServiceStatus()
    try:
        with session.begin():
            status.database = session.scalar(text("SELECT 1")) == 1
            status.vector = (
                session.scalar(
                    text(
                        "SELECT extversion = '1.0.0' AND ('[1,0]'::vector <=> '[0,1]'::vector) = 1 "
                        "FROM pg_extension WHERE extname = 'vector'"
                    )
                )
                is True
            )
            if session.scalars(
                text("SELECT version_num FROM alembic_version")
            ).all() == [REVISION]:
                probe = session.scalar(
                    select(WorkerProbe).order_by(WorkerProbe.queued_at.desc()).limit(1)
                )
                if probe:
                    status.last_probe = ProbeStatus.model_validate(
                        probe, from_attributes=True
                    )
                status.schema_current = True
    except SQLAlchemyError:
        # A missing extension, table or grant must not kill the API.
        pass
    try:
        status.redis = bool(broker.ping())
    except RedisError:
        pass
    return status
