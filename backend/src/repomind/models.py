"""Identity and access records. Repository access is also constrained by PostgreSQL RLS."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from repomind.database import Base


class User(Base):
    __tablename__ = "users"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    normalized_email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LoginSession(Base):
    __tablename__ = "sessions"
    __table_args__ = (
        CheckConstraint("expires_at > created_at", name="session_lifetime"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    token_digest: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Repository(Base):
    __tablename__ = "repositories"
    __table_args__ = (
        CheckConstraint(
            "source_kind IN ('github','local')", name="source_kind_allowed"
        ),
        CheckConstraint("length(trim(display_name)) > 0", name="repository_name"),
        Index(
            "uq_active_source",
            "created_by",
            "source_kind",
            "source_locator",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_repository_order", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    source_kind: Mapped[str] = mapped_column(String(8))
    source_locator: Mapped[str] = mapped_column(String(160))
    display_name: Mapped[str] = mapped_column(String(80))
    default_ref: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Member(Base):
    __tablename__ = "members"
    __table_args__ = (
        CheckConstraint("role IN ('owner','maintainer','viewer')", name="member_role"),
        Index("ix_user_repositories", "user_id", "repo_id"),
    )
    repo_id: Mapped[UUID] = mapped_column(
        ForeignKey("repositories.id"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    role: Mapped[str] = mapped_column(String(12))
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Credential(Base):
    __tablename__ = "credentials"
    __table_args__ = (
        CheckConstraint("scope = 'metadata:read'", name="credential_scope"),
        CheckConstraint("expires_at > created_at", name="credential_lifetime"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    repo_id: Mapped[UUID] = mapped_column(ForeignKey("repositories.id"), index=True)
    token_digest: Mapped[str] = mapped_column(String(64), unique=True)
    scope: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        CheckConstraint("decision IN ('allow','deny')", name="audit_decision"),
        Index("ix_actor_events", "actor_id", "occurred_at"),
        Index("ix_repo_events", "repo_id", "occurred_at"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    repo_id: Mapped[UUID | None] = mapped_column(ForeignKey("repositories.id"))
    resource_id: Mapped[UUID | None]
    action: Mapped[str] = mapped_column(String(64))
    decision: Mapped[str] = mapped_column(String(8))
    request_id: Mapped[UUID] = mapped_column(index=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Snapshot(Base):
    __tablename__ = "snapshots"
    __table_args__ = (
        UniqueConstraint("repo_id", "id"),
        UniqueConstraint("repo_id", "commit_oid", "policy"),
        ForeignKeyConstraint(
            ["repo_id", "previous_id"], ["snapshots.repo_id", "snapshots.id"]
        ),
        Index("ix_snapshot_order", "repo_id", "created_at", "id"),
        CheckConstraint(
            "included >= 0 AND excluded >= 0 AND total_bytes >= 0 AND processed + reused = included"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    repo_id: Mapped[UUID] = mapped_column(ForeignKey("repositories.id"))
    previous_id: Mapped[UUID | None]
    commit_oid: Mapped[str] = mapped_column(String(40))
    branch: Mapped[str] = mapped_column(String(120))
    provider: Mapped[str] = mapped_column(String(8))
    policy: Mapped[str] = mapped_column(String(64))
    manifest: Mapped[str] = mapped_column(String(64))
    acquired_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    included: Mapped[int]
    excluded: Mapped[int]
    total_bytes: Mapped[int]
    processed: Mapped[int]
    reused: Mapped[int]
    processed_bytes: Mapped[int]
    exclusions: Mapped[dict[str, int]] = mapped_column(JSONB)
    changes: Mapped[dict[str, int]] = mapped_column(JSONB)


class Branch(Base):
    __tablename__ = "branches"
    __table_args__ = (
        ForeignKeyConstraint(
            ["repo_id", "snapshot_id"], ["snapshots.repo_id", "snapshots.id"]
        ),
    )
    repo_id: Mapped[UUID] = mapped_column(
        ForeignKey("repositories.id"), primary_key=True
    )
    name: Mapped[str] = mapped_column(String(120), primary_key=True)
    snapshot_id: Mapped[UUID]
    generation: Mapped[int]


class Content(Base):
    __tablename__ = "source_content"
    repo_id: Mapped[UUID] = mapped_column(
        ForeignKey("repositories.id"), primary_key=True
    )
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)


class File(Base):
    __tablename__ = "manifest_files"
    __table_args__ = (
        ForeignKeyConstraint(
            ["repo_id", "snapshot_id"], ["snapshots.repo_id", "snapshots.id"]
        ),
        ForeignKeyConstraint(
            ["repo_id", "digest"], ["source_content.repo_id", "source_content.digest"]
        ),
        UniqueConstraint("repo_id", "snapshot_id", "path"),
        UniqueConstraint("repo_id", "snapshot_id", "id", name="uq_manifest_identity"),
        CheckConstraint("size >= 0"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    repo_id: Mapped[UUID]
    snapshot_id: Mapped[UUID]
    path: Mapped[str] = mapped_column(String(1024))
    oid: Mapped[str] = mapped_column(String(40))
    digest: Mapped[str] = mapped_column(String(64))
    size: Mapped[int]
    language: Mapped[str] = mapped_column(String(32))


class Change(Base):
    __tablename__ = "snapshot_changes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["repo_id", "snapshot_id"], ["snapshots.repo_id", "snapshots.id"]
        ),
        CheckConstraint("kind IN ('added','modified','deleted','renamed','unchanged')"),
    )
    repo_id: Mapped[UUID] = mapped_column(primary_key=True)
    snapshot_id: Mapped[UUID] = mapped_column(primary_key=True)
    path: Mapped[str] = mapped_column(String(1024), primary_key=True)
    kind: Mapped[str] = mapped_column(String(12))
    old_path: Mapped[str | None] = mapped_column(String(1024))


ACTIVE = ("queued", "acquiring", "scanning", "processing", "finalizing", "retry_wait")


class Job(Base):
    __tablename__ = "index_jobs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["repo_id", "target_id"],
            ["snapshots.repo_id", "snapshots.id"],
            name="fk_analysis_target",
        ),
        UniqueConstraint("repo_id", "target_id", "id", name="uq_job_target"),
        ForeignKeyConstraint(
            ["repo_id", "target_id", "search_analysis_id"],
            ["analyses.repo_id", "analyses.snapshot_id", "analyses.id"],
            name="fk_search_analysis",
            use_alter=True,
        ),
        CheckConstraint(
            "(search_analysis_id IS NULL AND search_kind IS NULL) OR (search_analysis_id IS NOT NULL AND target_id IS NOT NULL AND search_kind IS NOT NULL AND search_kind IN ('lexical','source','enriched'))",
            name="search_job_pair",
        ),
        Index("ix_syntax_history", "repo_id", "target_id", "generation"),
        ForeignKeyConstraint(
            ["repo_id", "snapshot_id"], ["snapshots.repo_id", "snapshots.id"]
        ),
        UniqueConstraint("repo_id", "id"),
        UniqueConstraint("repo_id", "generation"),
        UniqueConstraint("repo_id", "actor_id", "command"),
        Index("ix_job_order", "repo_id", "created_at", "id"),
        Index(
            "uq_job_active",
            "repo_id",
            unique=True,
            postgresql_where=text("finished_at IS NULL"),
        ),
        Index("ix_relay", "due", postgresql_where=text("finished_at IS NULL")),
        CheckConstraint(
            "(state IN ('completed','failed','cancelled')) = (finished_at IS NOT NULL)"
        ),
        CheckConstraint("(state = 'completed') = (snapshot_id IS NOT NULL)"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    repo_id: Mapped[UUID] = mapped_column(ForeignKey("repositories.id"))
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    command: Mapped[UUID]
    assistant: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    target_id: Mapped[UUID | None]
    search_analysis_id: Mapped[UUID | None]
    search_kind: Mapped[str | None] = mapped_column(String(12))
    request_digest: Mapped[str] = mapped_column(String(64))
    generation: Mapped[int]
    requested_ref: Mapped[str | None] = mapped_column(String(120))
    branch: Mapped[str | None] = mapped_column(String(120))
    commit_oid: Mapped[str | None] = mapped_column(String(40))
    snapshot_id: Mapped[UUID | None]
    state: Mapped[str] = mapped_column(String(16), default="queued")
    attempt: Mapped[int] = mapped_column(default=0)
    done: Mapped[int] = mapped_column(default=0)
    total: Mapped[int | None]
    error: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    due: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    cache_hit: Mapped[bool] = mapped_column(default=False)


class Attempt(Base):
    __tablename__ = "job_attempts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["repo_id", "job_id"], ["index_jobs.repo_id", "index_jobs.id"]
        ),
    )
    repo_id: Mapped[UUID] = mapped_column(primary_key=True)
    job_id: Mapped[UUID] = mapped_column(primary_key=True)
    number: Mapped[int] = mapped_column(primary_key=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str | None] = mapped_column(String(40))
    timings_ms: Mapped[dict[str, float]] = mapped_column(JSONB, default=dict)
    embedding_stats: Mapped[dict[str, int] | None] = mapped_column(JSONB)
