"""Owner-private assistant API. Session, repository and snapshot are rebound on every stream poll."""

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import timedelta
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from repomind.agent_tools import resolve
from repomind.ai_store import Conversation, Turn
from repomind.browsing import Key, Pinned, Repo, scope, snapshot
from repomind.generation import MODEL, REVISION, available, external_id, safe
from repomind.indexing import latest_index
from repomind.ingestion import finish, now
from repomind.models import Job, Snapshot
from repomind.ranking import tokens
from repomind.repositories import access
from repomind.retrieval import Mode
from repomind.security import DB, Actor, Principal, audit, config, current, digest
from repomind.sources import Failure
from repomind.syntax import Record

router = APIRouter(
    prefix="/api/v1/repositories/{repo_id}/snapshots/{snapshot_id}/assistant",
    tags=["assistant"],
)


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    conversation_id: UUID
    question: str = Field(min_length=1, max_length=900)
    error: str = Field("", max_length=250)
    mode: Mode = "vector"
    strategy: Literal["agent", "single", "retrieval"] = "agent"
    prefix: str = Field("", max_length=256)
    authorize_external: StrictBool = False


def lookup(
    db: Session, snap: Snapshot, actor: Principal, run_id: UUID
) -> tuple[Turn, Job]:
    row = db.execute(
        select(Turn, Job)
        .join(Job, Job.id == Turn.id)
        .where(
            Turn.repo_id == snap.repo_id,
            Turn.actor_id == actor.user.id,
            Turn.snapshot_id == snap.id,
            Turn.id == run_id,
            Job.assistant.is_(True),
            Job.actor_id == actor.user.id,
        )
    ).one_or_none()
    if not row:
        raise HTTPException(404)
    return row[0], row[1]


@router.post("/conversations", status_code=201)
def create(db: DB, repo: Repo, record: Pinned, actor: Actor) -> Record:
    if (
        db.scalar(
            select(func.count())
            .select_from(Conversation)
            .where(
                Conversation.repo_id == repo.id,
                Conversation.actor_id == actor.user.id,
                Conversation.created_at > now() - timedelta(hours=1),
            )
        )
        or 0
    ) >= 30:
        raise HTTPException(429)
    c = Conversation(repo_id=repo.id, actor_id=actor.user.id, snapshot_id=record.id)
    db.add(c)
    db.commit()
    return dict(id=c.id, snapshot_id=record.id)


@router.get("/conversations")
def conversations(db: DB, repo: Repo, record: Pinned, actor: Actor) -> Record:
    rows = db.scalars(
        select(Conversation)
        .where(
            Conversation.actor_id == actor.user.id,
            Conversation.repo_id == repo.id,
            Conversation.snapshot_id == record.id,
        )
        .order_by(Conversation.created_at.desc())
        .limit(30)
    )
    return dict(items=[dict(id=c.id, created_at=c.created_at) for c in rows])


@router.get("/conversations/{conversation_id}")
def history(
    db: DB, repo: Repo, record: Pinned, actor: Actor, conversation_id: UUID
) -> Record:
    c = db.get(Conversation, conversation_id)
    if not c or (c.repo_id, c.snapshot_id, c.actor_id) != (
        repo.id,
        record.id,
        actor.user.id,
    ):
        raise HTTPException(404)
    rows = db.execute(
        select(Turn, Job)
        .join(Job, Turn.id == Job.id)
        .where(
            Turn.conversation_id == c.id,
            Turn.actor_id == actor.user.id,
            Turn.repo_id == repo.id,
            Turn.snapshot_id == record.id,
        )
        .order_by(Turn.created_at.desc())
        .limit(40)
    )
    return dict(
        items=[
            dict(
                id=t.id,
                question=t.question[:150],
                objective=t.objective,
                state=j.state,
                created_at=t.created_at,
            )
            for t, j in rows
        ]
    )


@router.post("/runs/{objective}", status_code=202)
def submit(
    request: Request,
    response: Response,
    db: DB,
    actor: Actor,
    repo: Repo,
    record: Pinned,
    key: Key,
    objective: Literal["ask", "investigate"],
    body: Submission,
) -> Record:
    cfg = config(request)
    question = body.question + ("\nReported error: " + body.error if body.error else "")
    if (
        not safe(question)
        or (body.prefix and not safe(body.prefix))
        or len(set(tokens(question))) > 128
        or len(question) > cfg.search_query
        or (objective == "ask" and body.error)
    ):
        raise HTTPException(422)
    conv = db.get(Conversation, body.conversation_id)
    if not conv or (conv.actor_id, conv.repo_id, conv.snapshot_id) != (
        actor.user.id,
        repo.id,
        record.id,
    ):
        raise HTTPException(404)
    approval = ""
    if body.authorize_external:
        access(db, request, repo.id, actor.user.id, "manage")
        try:
            approval = external_id(cfg, repo.id)
        except Failure as err:
            raise HTTPException(403) from err
    signature = digest(objective + body.model_dump_json() + approval)
    job = db.scalar(
        select(Job).where(
            Job.repo_id == repo.id, Job.actor_id == actor.user.id, Job.command == key
        )
    )
    if job:
        if not job.assistant or job.request_digest != signature:
            raise HTTPException(409)
    else:
        index = latest_index(db, repo.id, record.id)
        if not index:
            raise HTTPException(409)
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
                    Job.assistant.is_(True),
                    Job.created_at > now() - timedelta(hours=1),
                )
            )
            or 0
        ) >= 60:
            raise HTTPException(429)
        job = Job(
            repo_id=repo.id,
            actor_id=actor.user.id,
            target_id=record.id,
            commit_oid=record.commit_oid,
            assistant=True,
            command=key,
            request_digest=signature,
            generation=latest.generation + 1 if latest else 1,
        )
        db.add(job)
        db.flush()
        settings = dict(
            mode=body.mode,
            prefix=body.prefix,
            strategy=body.strategy,
            external=approval,
            model=cfg.external_model if approval else MODEL,
            revision=approval or REVISION,
            provider="external" if approval else "local",
            policy="evidence-v3",
            error_length=len(body.error),
            tools=cfg.ai_tools,
            next_id=1,
        )
        db.add(
            Turn(
                id=job.id,
                repo_id=repo.id,
                snapshot_id=record.id,
                actor_id=actor.user.id,
                index_id=index.id,
                conversation_id=conv.id,
                question=question,
                objective=objective,
                settings=settings,
            )
        )
        audit(db, request, "agent.submitted", actor.user.id, repo.id, job.id)
        db.commit()
    response.headers["Location"] = (
        request.url.path.rsplit("/", 1)[0] + "/" + str(job.id)
    )
    return dict(id=job.id, state=job.state)


def public(turn: Turn, job: Job) -> Record:
    cp = turn.checkpoint
    return dict(
        id=str(turn.id),
        conversation_id=str(turn.conversation_id),
        snapshot_id=str(turn.snapshot_id),
        index_id=str(turn.index_id),
        commit=job.commit_oid,
        question=turn.question,
        objective=turn.objective,
        state=job.state,
        error=job.error,
        attempt=job.attempt,
        done=bool(job.finished_at),
        settings=turn.settings,
        events=cp.get("events", []),
        evidence=cp.get("refs", []),
        graph=cp.get("links", []),
        result=turn.result if job.state == "completed" else None,
        elapsed_ms=round(
            ((job.finished_at or now()) - job.created_at).total_seconds() * 1000, 2
        ),
    )


@router.get("/runs/{run_id}")
def read(db: DB, repo: Repo, record: Pinned, actor: Actor, run_id: UUID) -> Record:
    return public(*lookup(db, record, actor, run_id))


@router.get("/runs/{run_id}/evidence/{identifier}")
def evidence(
    request: Request,
    db: DB,
    repo: Repo,
    record: Pinned,
    actor: Actor,
    run_id: UUID,
    identifier: str,
) -> Record:
    turn, _ = lookup(db, record, actor, run_id)
    ref = next(
        (r for r in turn.checkpoint.get("refs", []) if r["id"] == identifier), None
    )
    if not ref:
        raise HTTPException(404)
    try:
        body = resolve(db, config(request), record, ref)
    except Failure as err:
        raise HTTPException(409) from err
    return dict(
        **ref,
        text=body,
        repo_id=repo.id,
        snapshot_id=record.id,
        commit=record.commit_oid,
    )


@router.post("/runs/{run_id}/cancel")
def cancel(
    request: Request, db: DB, repo: Repo, record: Pinned, actor: Actor, run_id: UUID
) -> Record:
    turn, job = lookup(db, record, actor, run_id)
    if not job.finished_at:
        finish(db, job, "cancelled")
        audit(db, request, "agent.cancelled", actor.user.id, repo.id, job.id)
        db.commit()
    elif job.state != "cancelled":
        raise HTTPException(409)
    return public(turn, job)


@router.get("/model")
def model(db: DB, repo: Repo, record: Pinned) -> Record:
    db.commit()
    return dict(model=MODEL, revision=REVISION, available=available(), context=2048)


@router.get("/evaluation")
def evaluation(repo: Repo, record: Pinned) -> Record:
    path = Path(__file__).with_name("agent_evaluation.json")
    if not path.exists():
        raise HTTPException(404)
    data: Record = json.loads(path.read_bytes())
    return data


def refresh(
    request: Request, repo_id: UUID, snapshot_id: UUID, user: UUID, identifier: UUID
) -> Record:
    with Session(request.app.state.engine) as db:
        actor = current(request, db)
        if actor.user.id != user:
            raise HTTPException(403)
        repo = scope(repo_id, request, db, actor)
        snap = snapshot(db, repo, snapshot_id)
        return public(*lookup(db, snap, actor, identifier))


@router.get("/runs/{run_id}/stream")
def stream(
    request: Request,
    db: DB,
    repo: Repo,
    record: Pinned,
    actor: Actor,
    run_id: UUID,
    last: Annotated[int, Header(alias="Last-Event-ID", ge=0, le=1000)] = 0,
) -> StreamingResponse:
    lookup(db, record, actor, run_id)
    args = (request, repo.id, record.id, actor.user.id, run_id)
    db.commit()

    async def events() -> AsyncIterator[str]:
        for _ in range(120):
            if await request.is_disconnected():
                return
            try:
                info = await asyncio.to_thread(refresh, *args)
            except HTTPException:
                yield "event: closed\ndata: {}\n\n"
                return
            frames = [("progress", dict(state=info["state"], events=info["events"]))]
            if info["done"]:
                answer = (info["result"] or {}).get("answer", {}).get("summary", "")
                frames.extend(
                    ("fragment", dict(text=answer[i : i + 48]))
                    for i in range(0, len(answer), 48)
                )
                frames.append(("terminal", dict(state=info["state"])))
            for i, (kind, payload) in enumerate(frames):
                if i and i <= last:
                    continue
                prefix = f"id: {i}\n" if i else ""
                yield (
                    prefix
                    + "event: "
                    + kind
                    + "\ndata: "
                    + json.dumps(payload)
                    + "\n\n"
                )
            if info["done"]:
                return
            await asyncio.sleep(0.6)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
