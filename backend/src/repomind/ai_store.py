"""Private, append-only conversation turns with an application checkpoint per job."""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from repomind.database import Base


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["repo_id", "snapshot_id"], ["snapshots.repo_id", "snapshots.id"]
        ),
        UniqueConstraint("repo_id", "snapshot_id", "actor_id", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    repo_id: Mapped[UUID]
    snapshot_id: Mapped[UUID]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Turn(Base):
    __tablename__ = "assistant_turns"
    __table_args__ = (
        ForeignKeyConstraint(
            ["repo_id", "snapshot_id", "actor_id", "conversation_id"],
            [
                "conversations.repo_id",
                "conversations.snapshot_id",
                "conversations.actor_id",
                "conversations.id",
            ],
        ),
        ForeignKeyConstraint(
            ["repo_id", "snapshot_id", "id"],
            ["index_jobs.repo_id", "index_jobs.target_id", "index_jobs.id"],
        ),
        ForeignKeyConstraint(
            ["repo_id", "snapshot_id", "index_id"],
            [
                "search_indexes.repo_id",
                "search_indexes.snapshot_id",
                "search_indexes.id",
            ],
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    actor_id: Mapped[UUID]
    repo_id: Mapped[UUID]
    snapshot_id: Mapped[UUID]
    index_id: Mapped[UUID]
    conversation_id: Mapped[UUID]
    question: Mapped[str] = mapped_column(Text)
    objective: Mapped[str] = mapped_column(Text)
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB)
    checkpoint: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
