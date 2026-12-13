"""Repository-local, immutable extraction records and commit-specific graph projection."""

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
from sqlalchemy.orm import Mapped, mapped_column

from repomind.database import Base


class Analysis(Base):
    __tablename__ = "analyses"
    __table_args__ = (
        ForeignKeyConstraint(
            ["repo_id", "snapshot_id", "id"],
            ["index_jobs.repo_id", "index_jobs.target_id", "index_jobs.id"],
        ),
        UniqueConstraint("repo_id", "snapshot_id", "id"),
        Index("ix_analysis_latest", "repo_id", "snapshot_id", "created_at"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    repo_id: Mapped[UUID]
    snapshot_id: Mapped[UUID]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    profile: Mapped[str] = mapped_column(String(64))
    fingerprint: Mapped[str] = mapped_column(String(64))
    versions: Mapped[dict[str, str]] = mapped_column(JSONB)
    stats: Mapped[dict[str, int]] = mapped_column(JSONB)


class Unit(Base):
    __tablename__ = "syntax_units"
    __table_args__ = (
        ForeignKeyConstraint(
            ["repo_id", "digest"], ["source_content.repo_id", "source_content.digest"]
        ),
        UniqueConstraint("repo_id", "digest", "language", "profile"),
    )
    repo_id: Mapped[UUID] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    digest: Mapped[str] = mapped_column(String(64))
    language: Mapped[str] = mapped_column(String(24))
    profile: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24))
    diagnostics: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    refs: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)


class Span:
    repo_id: Mapped[UUID] = mapped_column(primary_key=True)
    unit: Mapped[str] = mapped_column(String(64), primary_key=True)
    ordinal: Mapped[int] = mapped_column(primary_key=True)
    start_byte: Mapped[int]
    end_byte: Mapped[int]
    start_line: Mapped[int]
    end_line: Mapped[int]
    fingerprint: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(24))


def valid_span() -> CheckConstraint:
    return CheckConstraint(
        "ordinal>=0 AND start_byte>=0 AND end_byte>start_byte AND start_line>0 AND end_line>=start_line"
    )


class Symbol(Span, Base):
    __tablename__ = "symbols"
    __table_args__ = (
        valid_span(),
        ForeignKeyConstraint(
            ["repo_id", "unit"], ["syntax_units.repo_id", "syntax_units.key"]
        ),
        ForeignKeyConstraint(
            ["repo_id", "unit", "parent"],
            ["symbols.repo_id", "symbols.unit", "symbols.ordinal"],
        ),
        Index("ix_symbol_name", "repo_id", "name", "kind"),
    )
    parent: Mapped[int | None]
    name: Mapped[str | None]
    qualified: Mapped[str | None]
    signature: Mapped[str]
    documentation: Mapped[str | None]
    exported: Mapped[bool]
    async_function: Mapped[bool]


class Chunk(Span, Base):
    __tablename__ = "syntax_chunks"
    __table_args__ = (
        valid_span(),
        ForeignKeyConstraint(
            ["repo_id", "unit"], ["syntax_units.repo_id", "syntax_units.key"]
        ),
        ForeignKeyConstraint(
            ["repo_id", "unit", "symbol"],
            ["symbols.repo_id", "symbols.unit", "symbols.ordinal"],
        ),
    )
    symbol: Mapped[int | None]


class GraphNode(Base):
    __tablename__ = "graph_nodes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["repo_id", "snapshot_id", "analysis_id"],
            ["analyses.repo_id", "analyses.snapshot_id", "analyses.id"],
        ),
        ForeignKeyConstraint(
            ["repo_id", "snapshot_id", "file_id"],
            [
                "manifest_files.repo_id",
                "manifest_files.snapshot_id",
                "manifest_files.id",
            ],
        ),
        ForeignKeyConstraint(
            ["repo_id", "unit"], ["syntax_units.repo_id", "syntax_units.key"]
        ),
        ForeignKeyConstraint(
            ["repo_id", "unit", "symbol"],
            ["symbols.repo_id", "symbols.unit", "symbols.ordinal"],
        ),
        UniqueConstraint(
            "repo_id",
            "analysis_id",
            "file_id",
            "symbol",
            postgresql_nulls_not_distinct=True,
        ),
    )
    repo_id: Mapped[UUID] = mapped_column(primary_key=True)
    analysis_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    snapshot_id: Mapped[UUID]
    file_id: Mapped[UUID]
    unit: Mapped[str] = mapped_column(String(64))
    symbol: Mapped[int | None]
    component: Mapped[int | None]


class Edge(Base):
    __tablename__ = "dependency_edges"
    __table_args__ = (
        ForeignKeyConstraint(
            ["repo_id", "analysis_id", "source"],
            ["graph_nodes.repo_id", "graph_nodes.analysis_id", "graph_nodes.id"],
        ),
        ForeignKeyConstraint(
            ["repo_id", "analysis_id", "target"],
            ["graph_nodes.repo_id", "graph_nodes.analysis_id", "graph_nodes.id"],
        ),
        CheckConstraint("(resolution IN ('exact','heuristic')) = (target IS NOT NULL)"),
        Index("ix_outbound", "repo_id", "analysis_id", "source", "kind"),
        Index("ix_inbound", "repo_id", "analysis_id", "target", "kind"),
    )
    repo_id: Mapped[UUID] = mapped_column(primary_key=True)
    analysis_id: Mapped[UUID] = mapped_column(primary_key=True)
    ordinal: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[UUID]
    target: Mapped[UUID | None]
    kind: Mapped[str] = mapped_column(String(24))
    resolution: Mapped[str] = mapped_column(String(16))
    rule: Mapped[str] = mapped_column(String(48))
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB)
