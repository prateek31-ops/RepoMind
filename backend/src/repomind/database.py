from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, Engine, String, create_engine, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from repomind.config import DatabaseSettings


def open_engine(settings: DatabaseSettings) -> Engine:
    return create_engine(
        settings.database_url,
        pool_size=2,
        max_overflow=0,
        pool_pre_ping=True,
        pool_timeout=2,
        hide_parameters=True,
        connect_args={
            "connect_timeout": 2,
            "options": "-c statement_timeout=2000 -c lock_timeout=1000",
        },
    )


class Base(DeclarativeBase):
    pass


class WorkerProbe(Base):
    """One operator-requested, idempotent queue round trip."""

    __tablename__ = "worker_probes"
    __table_args__ = (
        CheckConstraint(
            "state IN ('queued','running','succeeded','failed')", name="probe_state"
        ),
        CheckConstraint(
            "(state IN ('succeeded','failed')) = (finished_at IS NOT NULL)",
            name="probe_terminal",
        ),
        CheckConstraint("finished_at >= queued_at", name="probe_time_order"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    state: Mapped[str] = mapped_column(String(12))
    queued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
