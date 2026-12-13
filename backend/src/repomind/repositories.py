"""Repository metadata only. Imported URLs and local IDs are never dereferenced."""

import re
from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, insert, select, text, tuple_, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from repomind.models import Credential, Job, Member, Repository, Snapshot, User
from repomind.screening import sensitive
from repomind.security import DB, Actor, audit, bind, config, current, deny, digest

Role = Literal["owner", "maintainer", "viewer"]
Kind = Literal["github", "local"]
router = APIRouter(prefix="/api/v1/repositories", tags=["repositories"])
GITHUB = re.compile(
    r"https://github\.com/([a-z0-9](?:[a-z0-9-]{0,37}[a-z0-9])?)/([a-z0-9_.-]{1,104})/?",
    re.I | re.ASCII,
)
LOCAL = re.compile(r"[a-zA-Z0-9_-]{1,64}")


def github_locator(url: str) -> str:
    match = GITHUB.fullmatch(url)
    if not match:
        raise ValueError("Expected an HTTPS GitHub repository URL")
    owner, name = match.groups()
    name = name.lower().removesuffix(".git")
    if (
        not name
        or name in {".", ".."}
        or len(name) > 100
        or "--" in owner
        or name.endswith(".git")
    ):
        raise ValueError("Invalid repository name")
    return owner.lower() + "/" + name


class Metadata(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    display_name: str | None = Field(default=None, min_length=1, max_length=80)
    default_ref: str | None = Field(default=None, min_length=1, max_length=120)

    @field_validator("display_name")
    @classmethod
    def printable(cls, value: str | None) -> str:
        if not value or not value.isprintable() or sensitive(value.encode()):
            raise ValueError("Invalid name")
        return value

    @field_validator("default_ref")
    @classmethod
    def branch(cls, value: str | None) -> str | None:
        if value and (
            not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._/-]*", value)
            or ".." in value
            or sensitive(value.encode())
            or any(
                not part or part.startswith(".") or part.endswith((".lock", "."))
                for part in value.split("/")
            )
        ):
            raise ValueError("Invalid branch")
        return value


class Registration(Metadata):
    source_kind: Kind
    source_locator: str = Field(min_length=1, max_length=200)

    @field_validator("source_locator", mode="before")
    @classmethod
    def exact_source(cls, value: object) -> object:
        if isinstance(value, str) and (
            value != value.strip() or sensitive(value.encode())
        ):
            raise ValueError("Unexpected source whitespace")
        return value


class RepoView(BaseModel):
    id: UUID
    display_name: str
    source_kind: str
    source_locator: str
    default_ref: str | None
    created_at: datetime
    role: str
    indexing_status: str = "not_indexed"


class Page(BaseModel):
    items: list[RepoView]
    next_cursor: str | None


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Role


class MemberView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    user_id: UUID
    role: str
    granted_at: datetime


def view(repo: Repository, role: str, db: Session | None = None) -> RepoView:
    status = "not_indexed"
    if db is not None:
        bind(db, "repo", repo.id)
        state = db.scalar(
            select(Job.state)
            .where(Job.repo_id == repo.id, Job.target_id.is_(None))
            .order_by(Job.generation.desc())
            .limit(1)
        )
        if state:
            status = state
            if state in ("completed", "failed", "cancelled") and db.scalar(
                select(Snapshot.id).where(Snapshot.repo_id == repo.id).limit(1)
            ):
                status = "ready"
    return RepoView(
        indexing_status=status,
        id=repo.id,
        display_name=repo.display_name,
        source_kind=repo.source_kind,
        source_locator=repo.source_locator,
        default_ref=repo.default_ref,
        created_at=repo.created_at,
        role=role,
    )


def access(
    db: Session,
    request: Request,
    repo_id: UUID,
    actor: UUID,
    permission: Literal["read", "edit", "manage"] = "read",
    *,
    lock: bool = False,
) -> tuple[Repository, str]:
    # Membership is read again after waiting for a concurrent writer.
    query = (
        select(Repository, Member.role)
        .join(Member, Member.repo_id == Repository.id)
        .where(
            Repository.id == repo_id,
            Repository.deleted_at.is_(None),
            Member.user_id == actor,
        )
    )
    row = db.execute(query).one_or_none()
    if row is None:
        deny(db, request, 404, "repository.hidden", actor, repo_id)
    if lock and row[1] in ("owner", "maintainer"):
        db.scalar(
            select(Repository.id).where(Repository.id == repo_id).with_for_update()
        )
        row = db.execute(query.execution_options(populate_existing=True)).one_or_none()
        if row is None:
            deny(db, request, 404, "repository.hidden", actor, repo_id)
    repo, role = row
    if (permission == "manage" and role != "owner") or (
        permission == "edit" and role == "viewer"
    ):
        deny(db, request, 403, "repository.forbidden", actor, repo_id)
    return repo, role


@router.post("", status_code=201)
def create(data: Registration, request: Request, db: DB, actor: Actor) -> RepoView:
    locator = data.source_locator
    settings = config(request)
    if data.source_kind == "github":
        try:
            locator = github_locator(locator)
        except ValueError as error:
            raise HTTPException(422) from error
    elif not LOCAL.fullmatch(locator) or locator not in settings.local_sources:
        raise HTTPException(422)
    user_id = actor.user.id
    repo_id = uuid4()
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": user_id.int >> 65})
    count = db.scalar(
        select(func.count())
        .select_from(Repository)
        .where(Repository.created_by == user_id, Repository.deleted_at.is_(None))
    )
    if (count or 0) >= settings.repository_limit:
        deny(db, request, 409, "repository.quota", user_id)
    try:
        db.execute(
            insert(Repository)
            .inline()
            .values(
                id=repo_id,
                created_by=user_id,
                source_kind=data.source_kind,
                source_locator=locator,
                display_name=data.display_name or locator.split("/")[-1][:80],
                default_ref=data.default_ref,
            )
        )
    except IntegrityError:
        deny(db, request, 409, "repository.duplicate", user_id)
    repo, role = access(db, request, repo_id, user_id)
    audit(db, request, "repository.created", user_id, repo_id)
    db.commit()
    return view(repo, role)


@router.get("")
def listing(
    db: DB,
    actor: Actor,
    limit: int = Query(20, ge=1, le=100),
    cursor: str | None = Query(None, max_length=100),
    q: str = Query("", max_length=80),
    source_kind: Kind | None = None,
    role: Role | None = None,
) -> Page:
    query = (
        select(Repository, Member.role)
        .join(Member, Member.repo_id == Repository.id)
        .where(Member.user_id == actor.user.id, Repository.deleted_at.is_(None))
    )
    if q:
        if not q.isprintable():
            raise HTTPException(422)
        query = query.where(Repository.display_name.icontains(q, autoescape=True))
    if source_kind:
        query = query.where(Repository.source_kind == source_kind)
    if role:
        query = query.where(Member.role == role)
    if cursor:
        try:
            stamp, identifier = cursor.split("|")
            moment = datetime.fromisoformat(stamp)
            if moment.tzinfo is None:
                raise ValueError
            query = query.where(
                tuple_(Repository.created_at, Repository.id)
                < (moment, UUID(identifier))
            )
        except (ValueError, OverflowError) as exc:
            raise HTTPException(422) from exc
    rows = db.execute(
        query.order_by(Repository.created_at.desc(), Repository.id.desc()).limit(
            limit + 1
        )
    ).all()
    items = [view(repo, member_role, db) for repo, member_role in rows[:limit]]
    next_cursor = (
        f"{items[-1].created_at.isoformat()}|{items[-1].id}"
        if len(rows) > limit
        else None
    )
    return Page(items=items, next_cursor=next_cursor)


@router.get("/{repo_id}")
def detail(repo_id: UUID, request: Request, db: DB) -> RepoView:
    auth = request.headers.get("authorization")
    if auth is None:
        return view(*access(db, request, repo_id, current(request, db).user.id), db)
    if not re.fullmatch(r"Bearer rm_[A-Za-z0-9_-]{43}", auth):
        deny(db, request, 401, "credential.invalid")
    fingerprint = digest(auth[7:])
    bind(db, "credential", fingerprint)
    key = db.scalar(
        select(Credential).where(
            Credential.token_digest == fingerprint,
            Credential.repo_id == repo_id,
            Credential.scope == "metadata:read",
            Credential.expires_at > func.now(),
            Credential.revoked_at.is_(None),
        )
    )
    if not key:
        deny(db, request, 401, "credential.invalid")
    bind(db, "actor", key.user_id)
    user = db.get(User, key.user_id)
    if not user or user.disabled_at:
        deny(db, request, 401, "credential.invalid")
    repo, _ = access(db, request, repo_id, key.user_id, "manage")
    return view(repo, "viewer", db)


@router.patch("/{repo_id}")
def edit(
    repo_id: UUID, data: Metadata, request: Request, db: DB, actor: Actor
) -> RepoView:
    repo, role = access(db, request, repo_id, actor.user.id, "edit", lock=True)
    if not data.model_fields_set:
        raise HTTPException(422)
    if data.display_name is not None:
        repo.display_name = data.display_name
    if "default_ref" in data.model_fields_set:
        repo.default_ref = data.default_ref
    audit(db, request, "repository.updated", actor.user.id, repo_id)
    response = view(repo, role, db)
    db.commit()
    return response


def revoke_keys(db: Session, repo_id: UUID, user: UUID | None = None) -> None:
    statement = update(Credential).where(
        Credential.repo_id == repo_id, Credential.revoked_at.is_(None)
    )
    if user:
        statement = statement.where(Credential.user_id == user)
    db.execute(statement.values(revoked_at=func.now()))


@router.delete("/{repo_id}", status_code=204)
def archive(repo_id: UUID, request: Request, db: DB, actor: Actor) -> None:
    repo, _ = access(db, request, repo_id, actor.user.id, "manage", lock=True)
    revoke_keys(db, repo_id)
    repo.deleted_at = datetime.now(UTC)
    audit(db, request, "repository.archived", actor.user.id, repo_id)
    db.commit()


@router.get("/{repo_id}/members")
def members(repo_id: UUID, request: Request, db: DB, actor: Actor) -> list[MemberView]:
    access(db, request, repo_id, actor.user.id, "manage")
    rows = db.scalars(
        select(Member)
        .where(Member.repo_id == repo_id)
        .order_by(Member.granted_at, Member.user_id)
    )
    return [MemberView.model_validate(row) for row in rows]


def change_member(
    request: Request,
    db: Session,
    repo_id: UUID,
    actor: UUID,
    target: UUID,
    role: Role | None,
) -> None:
    access(db, request, repo_id, actor, "manage", lock=True)
    existing = db.get(Member, (repo_id, target))
    if not existing and not role:
        deny(db, request, 404, "member.missing", actor, target)
    previous = existing.role if existing else None
    if previous == "owner" and role != "owner":
        count = db.scalar(
            select(func.count())
            .select_from(Member)
            .where(Member.repo_id == repo_id, Member.role == "owner")
        )
        if count == 1:
            deny(db, request, 409, "member.last_owner", actor, repo_id)
        revoke_keys(db, repo_id, target)
    if existing:
        if role:
            existing.role = role
            existing.granted_at = datetime.now(UTC)
        else:
            db.delete(existing)
    else:
        if (
            db.scalar(
                select(func.count())
                .select_from(Member)
                .where(Member.repo_id == repo_id)
            )
            or 0
        ) >= 100:
            deny(db, request, 409, "member.quota", actor, repo_id)
        db.add(Member(repo_id=repo_id, user_id=target, role=role))
    try:
        db.flush()
    except IntegrityError:
        deny(db, request, 404, "member.missing", actor, target)
    audit(
        db,
        request,
        f"member.{previous or 'none'}.{role or 'removed'}",
        actor,
        repo_id,
        target,
    )
    db.commit()


@router.put("/{repo_id}/members/{user_id}", status_code=204)
def grant(
    repo_id: UUID, user_id: UUID, data: Grant, request: Request, db: DB, actor: Actor
) -> None:
    change_member(request, db, repo_id, actor.user.id, user_id, data.role)


@router.delete("/{repo_id}/members/{user_id}", status_code=204)
def remove(
    repo_id: UUID, user_id: UUID, request: Request, db: DB, actor: Actor
) -> None:
    change_member(request, db, repo_id, actor.user.id, user_id, None)


class KeyInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    expires_at: datetime
    user_id: UUID
    scope: str


class IssuedKey(KeyInfo):
    token: str


@router.get("/{repo_id}/credentials")
def keys(repo_id: UUID, request: Request, db: DB, actor: Actor) -> list[KeyInfo]:
    access(db, request, repo_id, actor.user.id, "manage")
    rows = db.scalars(
        select(Credential)
        .where(
            Credential.repo_id == repo_id,
            Credential.revoked_at.is_(None),
            Credential.expires_at > func.now(),
        )
        .order_by(Credential.created_at, Credential.id)
    )
    return [KeyInfo.model_validate(row) for row in rows]


class KeyRequest(BaseModel):
    """No client-selectable scopes, actor, audience or expiry."""

    model_config = ConfigDict(extra="forbid")


@router.post("/{repo_id}/credentials", status_code=201)
def issue(
    repo_id: UUID, request: Request, db: DB, actor: Actor, data: KeyRequest
) -> IssuedKey:
    access(db, request, repo_id, actor.user.id, "manage", lock=True)
    if len(keys(repo_id, request, db, actor)) >= 10:
        deny(db, request, 409, "credential.quota", actor.user.id, repo_id)
    token = "rm_" + token_urlsafe(32)
    key = Credential(
        repo_id=repo_id,
        user_id=actor.user.id,
        scope="metadata:read",
        expires_at=datetime.now(UTC) + timedelta(hours=24),
        token_digest=digest(token),
    )
    db.add(key)
    db.flush()
    audit(db, request, "credential.issued", actor.user.id, repo_id, key.id)
    db.commit()
    return IssuedKey(**KeyInfo.model_validate(key).model_dump(), token=token)


@router.delete("/{repo_id}/credentials/{key_id}", status_code=204)
def revoke(repo_id: UUID, key_id: UUID, request: Request, db: DB, actor: Actor) -> None:
    access(db, request, repo_id, actor.user.id, "manage", lock=True)
    key = db.scalar(
        select(Credential).where(
            Credential.id == key_id,
            Credential.repo_id == repo_id,
            Credential.revoked_at.is_(None),
        )
    )
    if not key:
        deny(db, request, 404, "credential.missing", actor.user.id, key_id)
    key.revoked_at = datetime.now(UTC)
    audit(db, request, "credential.revoked", actor.user.id, repo_id, key_id)
    db.commit()
