"""Session-only ingestion commands and immutable source reads."""

from datetime import datetime, timedelta
from pathlib import PurePosixPath
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator
from sqlalchemy import func, select

from repomind.config import Settings
from repomind.ingestion import finish, now
from repomind.models import (
    Attempt,
    Branch,
    Change,
    Content,
    File,
    Job,
    Repository,
    Snapshot,
)
from repomind.repositories import access
from repomind.screening import sensitive
from repomind.security import DB, Actor, Principal, audit, bind, config, digest
from repomind.sources import Failure, branch_name

router = APIRouter(prefix="/api/v1/repositories/{repo_id}", tags=["ingestion"])
R = "/api/v1/repositories"


def scope(repo_id: UUID, request: Request, db: DB, actor: Actor) -> Repository:
    write = request.method == "POST"
    repo, _ = access(
        db, request, repo_id, actor.user.id, "edit" if write else "read", lock=write
    )
    bind(db, "repo", repo.id)
    return repo


Repo = Annotated[Repository, Depends(scope)]
Key = Annotated[UUID, Header(alias="Idempotency-Key")]


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid")
    branch: str | None = Field(None, max_length=120)

    @field_validator("branch")
    @classmethod
    def valid(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                branch_name(value)
            except Failure as exc:
                raise ValueError("Invalid branch") from exc
            if sensitive(value.encode()):
                raise ValueError("Invalid branch")
        return value


class Row(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class JobInfo(Row):
    target_id: UUID | None
    search_analysis_id: UUID | None
    search_kind: str | None
    id: UUID
    requested_ref: str | None
    branch: str | None
    commit_oid: str | None
    snapshot_id: UUID | None
    state: str
    attempt: int
    done: int
    total: int | None
    error: str | None
    created_at: datetime
    finished_at: datetime | None
    cache_hit: bool


class AttemptInfo(Row):
    number: int
    started_at: datetime
    ended_at: datetime | None
    outcome: str | None
    timings_ms: dict[str, float]
    embedding_stats: dict[str, int] | None


class History(JobInfo):
    attempts: list[AttemptInfo] = Field(default_factory=list)


class Window(BaseModel):
    offset: int = Field(0, ge=0, le=1000000)
    limit: int = Field(25, ge=1, le=100)


Paging = Annotated[Window, Query()]


class Page[T](BaseModel):
    items: list[T]
    next_offset: int | None


def page[T](items: list[T], window: Window) -> Page[T]:
    return Page(
        items=items[: window.limit],
        next_offset=window.offset + window.limit if len(items) > window.limit else None,
    )


def find_job(db: DB, repo: Repository, identifier: UUID, lock: bool = False) -> Job:
    stmt = select(Job).where(
        Job.repo_id == repo.id, Job.id == identifier, Job.assistant.is_(False)
    )
    job = db.scalar(stmt.with_for_update() if lock else stmt)
    if not job:
        raise HTTPException(404)
    return job


def submit(
    db: DB,
    request: Request,
    response: Response,
    actor: Principal,
    repo: Repository,
    key: UUID,
    command: Command,
    retry: UUID | None = None,
    target: Snapshot | None = None,
    analysis_id: UUID | None = None,
    search_kind: str | None = None,
) -> JobInfo:
    fingerprint = digest(
        (str(target.id) if target else "")
        + str(retry)
        + command.model_dump_json()
        + (str(analysis_id) + str(search_kind) if analysis_id else "")
    )
    job = db.scalar(
        select(Job).where(
            Job.repo_id == repo.id, Job.actor_id == actor.user.id, Job.command == key
        )
    )
    if job:
        if job.assistant or job.request_digest != fingerprint:
            raise HTTPException(409)
    else:
        if retry:
            old = find_job(db, repo, retry)
            if (
                old.state != "failed"
                or old.search_analysis_id != analysis_id
                or old.search_kind != search_kind
                or old.target_id != (target.id if target else None)
            ):
                raise HTTPException(409)
            ref = old.requested_ref
        else:
            ref = target.branch if target else command.branch or repo.default_ref
        if ref and sensitive(ref.encode()):
            raise HTTPException(422)
        latest = db.scalar(
            select(Job)
            .where(Job.repo_id == repo.id)
            .order_by(Job.generation.desc())
            .limit(1)
        )
        if latest and not latest.finished_at:
            raise HTTPException(409)
        if (
            db.scalar(
                select(func.count())
                .select_from(Job)
                .where(
                    Job.repo_id == repo.id,
                    Job.created_at > now() - timedelta(hours=1),
                    Job.assistant.is_(False),
                    Job.target_id.is_not(None) if target else Job.target_id.is_(None),
                    Job.search_analysis_id.is_not(None)
                    if analysis_id
                    else Job.search_analysis_id.is_(None),
                )
            )
            or 0
        ) >= 5:
            raise HTTPException(429, headers={"Retry-After": "3600"})
        job = Job(
            search_analysis_id=analysis_id,
            search_kind=search_kind,
            target_id=target.id if target else None,
            commit_oid=target.commit_oid if target else None,
            repo_id=repo.id,
            actor_id=actor.user.id,
            command=key,
            request_digest=fingerprint,
            requested_ref=ref,
            generation=latest.generation + 1 if latest else 1,
        )
        db.add(job)
        db.flush()
        audit(
            db,
            request,
            "search.submitted"
            if analysis_id
            else "syntax.submitted"
            if target
            else "ingestion.retry"
            if retry
            else "ingestion.submitted",
            actor.user.id,
            repo.id,
            job.id,
        )
        db.commit()
    response.headers["Location"] = f"{R}/{repo.id}/index-jobs/{job.id}"
    return JobInfo.model_validate(job)


@router.post("/index-jobs", status_code=202)
def start(
    db: DB,
    request: Request,
    response: Response,
    actor: Actor,
    repo: Repo,
    key: Key,
    command: Command,
) -> JobInfo:
    return submit(db, request, response, actor, repo, key, command)


@router.post("/index-jobs/{job_id}/retry", status_code=202)
def retry_job(
    db: DB,
    request: Request,
    response: Response,
    actor: Actor,
    repo: Repo,
    key: Key,
    job_id: UUID,
) -> JobInfo:
    return submit(db, request, response, actor, repo, key, Command(), job_id)


@router.post("/index-jobs/{job_id}/cancel")
def cancel(db: DB, request: Request, actor: Actor, repo: Repo, job_id: UUID) -> JobInfo:
    job = find_job(db, repo, job_id, True)
    if job.finished_at:
        if job.state != "cancelled":
            raise HTTPException(409)
    else:
        finish(db, job, "cancelled")
        audit(
            db,
            request,
            "search.cancelled"
            if job.search_analysis_id
            else "syntax.cancelled"
            if job.target_id
            else "ingestion.cancelled",
            actor.user.id,
            repo.id,
            job.id,
        )
        db.commit()
    return JobInfo.model_validate(job)


@router.get("/index-jobs")
def jobs(db: DB, repo: Repo, window: Paging) -> Page[JobInfo]:
    rows = db.scalars(
        select(Job)
        .where(Job.repo_id == repo.id, Job.target_id.is_(None))
        .order_by(Job.generation.desc())
        .offset(window.offset)
        .limit(window.limit + 1)
    )
    return page([JobInfo.model_validate(row) for row in rows], window)


@router.get("/index-jobs/{job_id}")
def history(db: DB, repo: Repo, job_id: UUID) -> History:
    result = History.model_validate(find_job(db, repo, job_id))
    rows = db.scalars(
        select(Attempt)
        .where(Attempt.repo_id == repo.id, Attempt.job_id == job_id)
        .order_by(Attempt.number)
    )
    result.attempts = [AttemptInfo.model_validate(row) for row in rows]
    return result


class BranchInfo(Row):
    name: str
    snapshot_id: UUID
    generation: int


@router.get("/branches")
def branches(db: DB, repo: Repo, window: Paging) -> Page[BranchInfo]:
    rows = db.scalars(
        select(Branch)
        .where(Branch.repo_id == repo.id)
        .order_by(Branch.name)
        .offset(window.offset)
        .limit(window.limit + 1)
    )
    return page([BranchInfo.model_validate(row) for row in rows], window)


class Stats(Row):
    id: UUID
    previous_id: UUID | None
    provider: str
    branch: str
    commit_oid: str
    state: Literal["ready"] = "ready"
    created_at: datetime
    acquired_at: datetime
    manifest: str
    policy: str
    included: int
    excluded: int
    processed: int
    reused: int
    total_bytes: int
    processed_bytes: int
    exclusions: dict[str, int]
    changes: dict[str, int]


@router.get("/snapshots")
def snapshots(db: DB, repo: Repo, window: Paging) -> Page[Stats]:
    rows = db.scalars(
        select(Snapshot)
        .where(Snapshot.repo_id == repo.id)
        .order_by(Snapshot.created_at.desc(), Snapshot.id.desc())
        .offset(window.offset)
        .limit(window.limit + 1)
    )
    return page([Stats.model_validate(row) for row in rows], window)


def snapshot(db: DB, repo: Repo, snapshot_id: UUID) -> Snapshot:
    row = db.scalar(
        select(Snapshot).where(Snapshot.id == snapshot_id, Snapshot.repo_id == repo.id)
    )
    if not row:
        raise HTTPException(404)
    return row


Pinned = Annotated[Snapshot, Depends(snapshot)]


@router.get("/snapshots/{snapshot_id}")
def details(record: Pinned) -> Stats:
    """Ready commit, indexing statistics, exclusion counts and change summary."""
    return Stats.model_validate(record)


class Delta(Row):
    path: str
    old_path: str | None
    kind: str


@router.get("/snapshots/{snapshot_id}/changes")
def invalidations(db: DB, record: Pinned, window: Paging) -> Page[Delta]:
    rows = db.scalars(
        select(Change)
        .where(Change.repo_id == record.repo_id, Change.snapshot_id == record.id)
        .order_by(Change.path)
        .offset(window.offset)
        .limit(window.limit + 1)
    )
    return page([Delta.model_validate(row) for row in rows], window)


class FileInfo(Row):
    id: UUID
    path: str
    size: int
    language: str
    oid: str
    digest: str
    encoding: Literal["utf-8"] = "utf-8"

    @computed_field
    def filename(self) -> str:
        return PurePosixPath(self.path).name

    @computed_field
    def extension(self) -> str:
        return PurePosixPath(self.path).suffix


@router.get("/snapshots/{snapshot_id}/files")
def files(db: DB, record: Pinned, window: Paging) -> Page[FileInfo]:
    rows = db.scalars(
        select(File)
        .where(File.repo_id == record.repo_id, File.snapshot_id == record.id)
        .order_by(File.path)
        .offset(window.offset)
        .limit(window.limit + 1)
    )
    return page([FileInfo.model_validate(row) for row in rows], window)


class Node(BaseModel):
    name: str
    file_id: UUID | None


@router.get("/snapshots/{snapshot_id}/tree")
def tree(
    db: DB,
    record: Pinned,
    prefix: str = Query("", max_length=1024),
    offset: int = Query(0, ge=0, le=1000000),
    limit: int = Query(50, ge=1, le=100),
) -> Page[Node]:
    """Direct children of an exact virtual directory. No filesystem access."""
    if prefix and (
        not prefix.endswith("/")
        or any(p in {"", ".", ".."} for p in prefix[:-1].split("/"))
    ):
        raise HTTPException(422)
    stmt = select(File.path, File.id).where(
        File.repo_id == record.repo_id,
        File.snapshot_id == record.id,
        File.path.startswith(prefix, autoescape=True),
    )
    children: dict[str, UUID | None] = {}
    for path, identifier in db.execute(stmt):
        name, slash, _ = path[len(prefix) :].partition("/")
        children[name] = None if slash else identifier
    nodes = [
        Node(name=k, file_id=children[k])
        for k in sorted(children, key=lambda k: (children[k] is not None, k))[
            offset : offset + limit + 1
        ]
    ]
    return page(nodes, Window(offset=offset, limit=limit))


class Source(BaseModel):
    snapshot_id: UUID
    commit_oid: str
    file_id: UUID
    path: str
    start_line: int
    end_line: int
    next_byte: int | None
    text: str


@router.get("/snapshots/{snapshot_id}/files/{file_id}/content")
def content(
    request: Request,
    db: DB,
    record: Pinned,
    file_id: UUID,
    offset: int = Query(0, ge=0, le=1 << 20),
    line: int | None = Query(None, ge=1, le=1 << 20),
) -> Source:
    return read_content(config(request), db, record, file_id, offset, line)


def read_content(
    cfg: Settings,
    db: DB,
    record: Snapshot,
    file_id: UUID,
    offset: int,
    line: int | None,
) -> Source:
    row = db.execute(
        select(File.path, Content.data)
        .join(
            Content, (File.repo_id == Content.repo_id) & (File.digest == Content.digest)
        )
        .where(
            File.repo_id == record.repo_id,
            File.snapshot_id == record.id,
            File.id == file_id,
        )
    ).one_or_none()
    if not row:
        raise HTTPException(404)
    data = bytes(row.data)
    if line is not None:
        if offset or line > data.count(b"\n") + 1:
            raise HTTPException(422)
        for _ in range(line - 1):
            offset = data.index(b"\n", offset) + 1
    if offset > len(data) or (offset < len(data) and data[offset] & 192 == 128):
        raise HTTPException(422)
    # Leave room for UTF-8 path and metadata plus worst-case escapes in screened text.
    end = min(len(data), offset + (cfg.response_bytes - 3072) // 2)
    while end < len(data) and data[end] & 192 == 128:
        end -= 1
    if end < len(data):
        newline = data.rfind(b"\n", offset, end)
        if newline >= offset:
            end = newline + 1
    chunk = data[offset:end]
    start = 1 + data.count(b"\n", 0, offset)
    return Source(
        snapshot_id=record.id,
        commit_oid=record.commit_oid,
        file_id=file_id,
        path=row.path,
        start_line=start,
        end_line=start + chunk.removesuffix(b"\n").count(b"\n"),
        next_byte=end if end < len(data) else None,
        text=chunk.decode("utf-8"),
    )
