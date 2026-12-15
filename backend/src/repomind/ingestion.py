"""Durable commands, bounded attempts and atomic snapshot publication."""

import asyncio
import random
import time
import zlib
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import Engine, insert, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from repomind.config import Settings
from repomind.localgit import LocalGit
from repomind.manifest import (
    Artifact,
    Manifest,
    build,
    changes,
    language,
    policy,
)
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
from repomind.observability import logger
from repomind.screening import sensitive
from repomind.security import bind
from repomind.sources import Budget, Failure, GitHub, Reader

LEASE = 45


def now() -> datetime:
    return datetime.now(UTC)


def dispatch(engine: Engine, send: Callable[[str], None]) -> None:
    # Reserve before sending, including when a message was lost after successful publication.
    with engine.begin() as conn:
        ids = conn.scalars(text("SELECT * FROM rm_dispatch()")).all()
    for identifier in ids:
        send(str(identifier))


async def relay(engine: Engine) -> None:
    from repomind.worker import ingest

    def send(identifier: str) -> None:
        ingest.apply_async(args=(identifier,), retry=False)

    while True:
        try:
            await asyncio.to_thread(dispatch, engine, send)
        except Exception:
            logger.warning("relay", extra={"event": "dispatch_deferred"})
        await asyncio.sleep(2)


def finish(db: Session, job: Job, state: str, error: str | None = None) -> None:
    job.state = state
    job.error = error
    job.finished_at = now()
    job.lease_until = None
    if job.attempt:
        attempt = db.get(Attempt, (job.repo_id, job.id, job.attempt))
        if attempt and attempt.ended_at is None:
            attempt.ended_at = now()
            attempt.outcome = error or state


class LostLease(Exception):
    pass


@contextmanager
def transaction(
    engine: Engine, identifier: UUID, epoch: int | None = None
) -> Iterator[tuple[Session, Job, Repository]]:
    with Session(engine, expire_on_commit=False) as db, db.begin():
        scope = db.execute(
            text("SELECT * FROM rm_job_scope(:target)"), {"target": identifier}
        ).one_or_none()
        if not scope:
            db.commit()
            raise LostLease
        bind(db, "actor", scope.actor)
        bind(db, "repo", scope.repo)
        bind(db, "job", identifier)
        # Same lock order as admission and permission changes. No I/O in this scope.
        repo = db.get(Repository, scope.repo, with_for_update=True)
        job = db.get(Job, identifier, with_for_update=True)
        if (
            not repo
            or not job
            or job.finished_at
            or db.scalar(text("SELECT rm_role(:target)"), {"target": scope.repo})
            not in ("maintainer", "owner")
            or (
                epoch is not None
                and (
                    job.attempt != epoch
                    or not job.lease_until
                    or job.lease_until <= now()
                )
            )
        ):
            raise LostLease
        yield db, job, repo


def claim(
    engine: Engine, identifier: UUID, cfg: Settings
) -> tuple[Job, Repository] | None:
    with transaction(engine, identifier) as (db, job, repo):
        if job.available_at > now() or (job.lease_until and job.lease_until > now()):
            return None
        if job.lease_until:
            if job.attempt > cfg.ingestion_retries:
                finish(db, job, "failed", "lease_expired")
                return None
            previous = db.get_one(Attempt, (job.repo_id, job.id, job.attempt))
            previous.ended_at = now()
            previous.outcome = "lease_expired"
        job.attempt += 1
        job.lease_until = now() + timedelta(seconds=LEASE)
        job.due = job.lease_until
        job.state = (
            "planning"
            if job.assistant
            else "indexing"
            if job.search_analysis_id
            else "parsing"
            if job.target_id
            else "acquiring"
        )
        job.total = None
        job.done = 0
        job.error = None
        db.add(Attempt(repo_id=job.repo_id, job_id=job.id, number=job.attempt))
        return job, repo


def publish(
    db: Session, job: Job, snapshot_id: UUID, hit: bool, timings: dict[str, float]
) -> None:
    branch = job.branch
    assert branch
    statement = pg_insert(Branch).values(
        repo_id=job.repo_id,
        name=branch,
        snapshot_id=snapshot_id,
        generation=job.generation,
    )
    switched = db.scalar(
        statement.on_conflict_do_update(
            index_elements=[Branch.repo_id, Branch.name],
            set_={"generation": job.generation, "snapshot_id": snapshot_id},
            where=Branch.generation < job.generation,
        ).returning(Branch.generation)
    )
    if not switched:
        raise LostLease
    attempt = db.get_one(Attempt, (job.repo_id, job.id, job.attempt))
    attempt.timings_ms = timings
    job.cache_hit = hit
    job.snapshot_id = snapshot_id
    finish(db, job, "completed")


def persist(
    db: Session, snapshot: Snapshot, result: Manifest, old: dict[str, Artifact]
) -> None:
    events = changes(old, result.files)
    snapshot.changes = dict(Counter(e.kind for e in events))
    db.add(snapshot)
    db.flush()
    repo = snapshot.repo_id
    if result.content:
        db.execute(
            pg_insert(Content).on_conflict_do_nothing(),
            [
                {"repo_id": repo, "digest": key, "data": data}
                for key, data in result.content.items()
            ],
        )
    if result.files:
        db.execute(
            insert(File),
            [
                {
                    "repo_id": repo,
                    "snapshot_id": snapshot.id,
                    "path": path,
                    "digest": a.digest,
                    "size": a.size,
                    "oid": a.oid,
                    "language": language(path),
                }
                for path, a in result.files.items()
            ],
        )
    if events:
        db.execute(
            insert(Change),
            [
                {
                    "repo_id": repo,
                    "snapshot_id": snapshot.id,
                    "path": e.path,
                    "kind": e.kind,
                    "old_path": e.old_path,
                }
                for e in events
            ],
        )


def acquire(engine: Engine, cfg: Settings, job: Job, repo: Repository) -> None:
    start = time.monotonic()
    last = start
    done = 0

    def heartbeat() -> None:
        nonlocal last
        if time.monotonic() - last < 5:
            return
        with transaction(engine, job.id, job.attempt) as (_, work, _repo):
            work.done = done
            work.lease_until = now() + timedelta(seconds=LEASE)
            work.due = work.lease_until
        last = time.monotonic()

    budget = Budget(cfg, heartbeat)
    reader: Reader
    if repo.source_kind == "github":
        remote = GitHub(repo.source_locator, budget)
        if job.commit_oid:
            remote.verify()
        reader = remote
    else:
        allowed = cfg.local_grants.get(repo.source_locator, [])
        if str(repo.created_by) not in allowed and "*" not in allowed:
            raise Failure("local_not_approved")
        reader = LocalGit(Path("/sources"), repo.source_locator, budget)
    if job.branch and job.commit_oid:
        name, commit = job.branch, job.commit_oid
    else:
        name, commit = reader.resolve(job.requested_ref)
    if sensitive(name.encode()):
        raise Failure("invalid_ref")
    acquired = now()
    profile = policy(cfg)
    timings = {"resolve": (time.monotonic() - start) * 1000}
    with transaction(engine, job.id, job.attempt) as (db, work, _):
        work.branch = name
        work.commit_oid = commit
        work.state = "scanning"
        hit = db.scalar(
            select(Snapshot).where(
                Snapshot.repo_id == repo.id,
                Snapshot.commit_oid == commit,
                Snapshot.policy == profile,
            )
        )
        if hit:
            work.total = work.done = 0
            publish(db, work, hit.id, True, timings)
            return
        branch = db.get(Branch, (repo.id, name))
        previous = db.get(Snapshot, branch.snapshot_id) if branch else None
        if previous is None:
            previous = db.scalar(
                select(Snapshot)
                .where(Snapshot.repo_id == repo.id)
                .order_by(Snapshot.created_at.desc(), Snapshot.id.desc())
                .limit(1)
            )
        old: dict[str, Artifact] = {}
        if previous:
            old = {
                f.path: Artifact(f.oid, f.digest, f.size)
                for f in db.scalars(
                    select(File).where(
                        File.repo_id == repo.id, File.snapshot_id == previous.id
                    )
                )
            }
    stage = time.monotonic()
    entries = list(reader.entries(commit))
    if isinstance(reader, GitHub):
        from repomind.manifest import path_rule

        known = (
            {a.oid for a in old.values()}
            if previous and previous.policy == profile
            else set()
        )
        reader.prefetch(
            commit,
            {
                e.path: e.oid
                for e in entries
                if e.oid not in known and not path_rule(e, cfg)
            },
        )
    timings["scan"] = (time.monotonic() - stage) * 1000
    with transaction(engine, job.id, job.attempt) as (_, work, _repo):
        work.state = "processing"
        work.total = len(entries)

    def progress(n: int) -> None:
        nonlocal done
        done = n
        budget.charge()

    stage = time.monotonic()
    result = build(
        reader,
        entries,
        cfg,
        old.values() if previous and previous.policy == profile else (),
        progress,
    )
    timings["process"] = (time.monotonic() - stage) * 1000
    with transaction(engine, job.id, job.attempt) as (_, work, _repo):
        work.state = "finalizing"
        work.done = len(entries)
    stage = time.monotonic()
    snapshot = Snapshot(
        id=uuid4(),
        repo_id=repo.id,
        previous_id=previous.id if previous else None,
        commit_oid=commit,
        branch=name,
        provider=repo.source_kind,
        policy=profile,
        manifest=result.checksum,
        acquired_at=acquired,
        included=len(result.files),
        excluded=result.skipped.total(),
        exclusions=dict(result.skipped),
        total_bytes=result.total,
        processed=result.processed,
        reused=len(result.files) - result.processed,
        processed_bytes=sum(map(len, result.content.values())),
    )
    with transaction(engine, job.id, job.attempt) as (db, work, _):
        persist(db, snapshot, result, old)
        timings["persist"] = (time.monotonic() - stage) * 1000
        if not work.lease_until or work.lease_until <= now():
            raise LostLease
        if time.monotonic() > budget.deadline:
            raise Failure("timeout", True)
        publish(db, work, snapshot.id, False, timings)


def failure(engine: Engine, job: Job, cfg: Settings, error: Failure) -> None:
    with transaction(engine, job.id, job.attempt) as (db, work, _):
        if error.transient and work.attempt <= cfg.ingestion_retries:
            attempt = db.get_one(Attempt, (work.repo_id, work.id, work.attempt))
            attempt.ended_at = now()
            attempt.outcome = error.code
            work.state = "retry_wait"
            work.error = error.code
            work.lease_until = None
            delay = 60 if error.code == "rate_limited" else 2**work.attempt
            work.available_at = work.due = now() + timedelta(
                seconds=delay + random.random()
            )
        else:
            finish(db, work, "failed", error.code)


def execute(engine: Engine, cfg: Settings, identifier: UUID) -> None:
    try:
        claimed = claim(engine, identifier, cfg)
        if not claimed:
            return
        job, repo = claimed
        try:
            if job.assistant:
                from repomind.agent import execute_agent

                execute_agent(engine, cfg, job)
            elif job.search_analysis_id:
                from repomind.indexing import build_index

                build_index(engine, cfg, job)
            elif job.target_id:
                from repomind.analysis import analyze

                analyze(engine, cfg, job, repo)
            else:
                acquire(engine, cfg, job, repo)
        except LostLease:
            raise
        except Failure as exc:
            failure(engine, job, cfg, exc)
        except SQLAlchemyError:
            failure(engine, job, cfg, Failure("storage", True))
        except (
            OSError,
            ValueError,
            KeyError,
            IndexError,
            StopIteration,
            TypeError,
            zlib.error,
        ):
            failure(engine, job, cfg, Failure("invalid_source"))
        except Exception as exc:
            code = (
                "timeout"
                if type(exc).__name__ == "SoftTimeLimitExceeded"
                else "internal"
            )
            failure(engine, job, cfg, Failure(code, code == "timeout"))
    except LostLease:
        return
