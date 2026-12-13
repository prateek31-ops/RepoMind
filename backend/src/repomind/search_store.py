"""Repository-local vector cache and immutable per-index document occurrences."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql.base import ischema_names
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import UserDefinedType

from repomind.database import Base


class Vector(UserDefinedType[str]):
    cache_ok = True

    def __init__(self, dimensions: int = 384):
        self.dimensions = int(dimensions)

    def get_col_spec(self, **kw: Any) -> str:
        return f"vector({self.dimensions})"


ischema_names["vector"] = Vector


class Embedding(Base):
    __tablename__ = "embeddings"
    __table_args__ = (
        CheckConstraint("tokens>=0 AND windows>0"),
        ForeignKeyConstraint(["repo_id"], ["repositories.id"]),
    )
    repo_id: Mapped[UUID] = mapped_column(primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), primary_key=True)
    profile: Mapped[str] = mapped_column(String(64))
    value: Mapped[str] = mapped_column(Vector())
    tokens: Mapped[int]
    windows: Mapped[int]


class SearchIndex(Base):
    __tablename__ = "search_indexes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["repo_id", "snapshot_id", "id"],
            ["index_jobs.repo_id", "index_jobs.target_id", "index_jobs.id"],
        ),
        ForeignKeyConstraint(
            ["repo_id", "snapshot_id", "analysis_id"],
            ["analyses.repo_id", "analyses.snapshot_id", "analyses.id"],
        ),
        UniqueConstraint("repo_id", "id"),
        UniqueConstraint("repo_id", "snapshot_id", "id"),
        Index("ix_search_latest", "repo_id", "snapshot_id", "created_at"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    repo_id: Mapped[UUID]
    snapshot_id: Mapped[UUID]
    analysis_id: Mapped[UUID]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    profile: Mapped[str] = mapped_column(String(64))
    fingerprint: Mapped[str] = mapped_column(String(64))
    configuration: Mapped[dict[str, Any]] = mapped_column(JSONB)
    stats: Mapped[dict[str, Any]] = mapped_column(JSONB)


class Document(Base):
    __tablename__ = "search_documents"
    __table_args__ = (
        ForeignKeyConstraint(
            ["repo_id", "snapshot_id", "index_id"],
            [
                "search_indexes.repo_id",
                "search_indexes.snapshot_id",
                "search_indexes.id",
            ],
        ),
        ForeignKeyConstraint(
            ["repo_id", "unit", "ordinal"],
            ["syntax_chunks.repo_id", "syntax_chunks.unit", "syntax_chunks.ordinal"],
        ),
        ForeignKeyConstraint(
            ["repo_id", "embedding"], ["embeddings.repo_id", "embeddings.fingerprint"]
        ),
        ForeignKeyConstraint(
            ["repo_id", "snapshot_id", "file_id"],
            [
                "manifest_files.repo_id",
                "manifest_files.snapshot_id",
                "manifest_files.id",
            ],
        ),
        UniqueConstraint("repo_id", "index_id", "file_id", "ordinal"),
        CheckConstraint("length>0 AND position>=0"),
    )
    repo_id: Mapped[UUID] = mapped_column(primary_key=True)
    index_id: Mapped[UUID] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    snapshot_id: Mapped[UUID]
    file_id: Mapped[UUID]
    file_node: Mapped[UUID]
    owner: Mapped[UUID | None]
    unit: Mapped[str] = mapped_column(String(64))
    ordinal: Mapped[int]
    embedding: Mapped[str | None] = mapped_column(String(64))
    length: Mapped[int]
    path: Mapped[str]
    language: Mapped[str]
    symbol: Mapped[str | None]
    kind: Mapped[str | None]
    is_test: Mapped[bool]
    start_byte: Mapped[int]
    end_byte: Mapped[int]
    start_line: Mapped[int]
    end_line: Mapped[int]
    digest: Mapped[str] = mapped_column(String(64))


class Posting(Base):
    __tablename__ = "search_postings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["repo_id", "index_id"], ["search_indexes.repo_id", "search_indexes.id"]
        ),
    )
    repo_id: Mapped[UUID] = mapped_column(primary_key=True)
    index_id: Mapped[UUID] = mapped_column(primary_key=True)
    term: Mapped[str] = mapped_column(String(128), primary_key=True)
    counts: Mapped[dict[str, int]] = mapped_column(JSONB)
