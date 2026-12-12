"""Identity and access records. Repository access is also constrained by PostgreSQL RLS."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, func, text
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
