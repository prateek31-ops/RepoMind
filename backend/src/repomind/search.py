"""Session-bound search, immutable index selection and explicitly local evaluation."""

import json
from pathlib import Path
from time import monotonic
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from repomind.analysis import fingerprint
from repomind.browsing import (
    Command,
    JobInfo,
    Key,
    Pinned,
    Repo,
    history,
    snapshot,
    submit,
)
from repomind.embeddings import Local, Provider, check_inputs, checked, configuration
from repomind.indexing import latest_index
from repomind.intelligence import latest
from repomind.models import Job
from repomind.ranking import LEXICAL
from repomind.repositories import access
from repomind.retrieval import Mode, Query, elapsed, retrieve
from repomind.screening import sensitive
from repomind.search_store import SearchIndex
from repomind.security import DB, Actor, bind, config, current
from repomind.sources import Failure
from repomind.syntax import Record

router = APIRouter(prefix="/api/v1/repositories/{repo_id}", tags=["retrieval"])
INDEX = "/snapshots/{snapshot_id}/search-index"


class Build(BaseModel):
    model_config = ConfigDict(extra="forbid")
    analysis_id: UUID
    kind: Literal["enriched", "source", "lexical"] = "enriched"
    retry: UUID | None = None


@router.post(INDEX, status_code=202)
def start(
    db: DB,
    request: Request,
    response: Response,
    actor: Actor,
    repo: Repo,
    record: Pinned,
    key: Key,
    body: Build,
) -> JobInfo:
    if not latest(db, record, body.analysis_id):
        raise HTTPException(404)
    return submit(
        db,
        request,
        response,
        actor,
        repo,
        key,
        Command(),
        body.retry,
        record,
        body.analysis_id,
        body.kind,
    )


@router.get(INDEX)
def status(db: DB, record: Pinned, repo: Repo) -> Record:
    job = db.scalar(
        select(Job.id)
        .where(
            Job.repo_id == repo.id,
            Job.target_id == record.id,
            Job.search_analysis_id.is_not(None),
        )
        .order_by(Job.generation.desc())
        .limit(1)
    )
    run = latest_index(db, repo.id, record.id)
    return dict(
        job=history(db, repo, job).model_dump() if job else None,
        index=dict(
            id=run.id,
            analysis_id=run.analysis_id,
            snapshot_id=run.snapshot_id,
            commit_oid=record.commit_oid,
            profile=run.profile,
            configuration=run.configuration,
            stats=run.stats,
            fingerprint=run.fingerprint,
            created_at=run.created_at,
        )
        if run
        else None,
    )


@router.get("/search-model")
def model(db: DB, request: Request, repo: Repo) -> Record:
    cfg = config(request)
    db.commit()
    result = configuration("enriched", cfg.embed_tokens)
    try:
        local = Local(min(cfg.embed_timeout, 3)).request()
        return dict(result, available=True, load_ms=local["load_ms"])
    except Failure:
        return dict(result, available=False)


@router.get("/evaluations")
def evaluation(repo: Repo) -> Record:
    # Only the fixed, non-private reference benchmark is distributed.
    path = Path(__file__).with_name("evaluation.json")
    if not path.is_file():
        raise HTTPException(404)
    result: Record = json.loads(path.read_bytes())
    return result


def query_vector(index: SearchIndex, model: Provider, query: str) -> list[float]:
    if index.configuration.get("lexical") != LEXICAL:
        raise Failure("index_revision")
    if not index.stats["semantic"]:
        raise Failure("lexical_only")
    limit = index.configuration["limit"]
    profile = configuration(index.configuration["preprocessing"], limit, model.revision)
    if fingerprint(profile) != index.profile:
        raise Failure("model_revision")
    check_inputs([query])
    result: list[float] = checked(model.encode([query], limit), 1).rows[0]["value"]
    return result


def run_search(
    repo_id: UUID,
    request: Request,
    actor: Actor,
    db: DB,
    q: Query,
    provider: Provider | None = None,
) -> Record:
    start_time = monotonic()
    cfg = config(request)
    actor_id = actor.user.id
    if (
        not q.query.strip()
        or len(q.query) > cfg.search_query
        or (q.candidates or cfg.search_candidates) > cfg.search_candidates
        or q.top_k > (q.candidates or cfg.search_candidates)
        or any(len(k) > 24 for k in q.kinds)
        or any(
            "\x00" in v or sensitive(v.encode()) for v in (q.query, q.path, *q.kinds)
        )
    ):
        raise HTTPException(422)
    repo, _ = access(db, request, repo_id, actor_id)
    bind(db, "repo", repo_id)
    record = snapshot(db, repo, q.snapshot_id)
    index = latest_index(db, repo_id, record.id, q.index_id)
    if index is None:
        raise HTTPException(404 if q.index_id else 409)
    if index.configuration.get("lexical") != LEXICAL:
        raise HTTPException(409)
    db.commit()
    count = request.app.state.broker.eval(
        "local c=redis.call('INCR',KEYS[1]); if c==1 then redis.call('EXPIRE',KEYS[1],60) end; return c",
        1,
        "rm:search:" + str(actor_id),
    )
    if int(count) > 240:
        raise HTTPException(429, headers={"Retry-After": "60"})
    model = provider or Local(cfg.embed_timeout)
    mode: Mode = q.mode
    vector = None
    reason = None
    stage = monotonic()
    if mode != "keyword":
        try:
            vector = query_vector(index, model, q.query)
        except Failure as err:
            if not q.fallback:
                raise HTTPException(409) from err
            mode = "keyword"
            reason = err.code
    ms = elapsed(stage) if q.mode != "keyword" else 0.0
    # No connection, principal lock or transaction across inference. Re-authorize
    # and keep the original immutable run even if another index just completed.
    principal = current(request, db)
    if principal.user.id != actor_id:
        raise HTTPException(403)
    access(db, request, repo_id, actor_id)
    bind(db, "repo", repo_id)
    try:
        result = retrieve(db, cfg, record, index, q, mode, vector, ms)
    except Failure as err:
        raise HTTPException(409) from err
    result["fallback_reason"] = reason
    result["timings_ms"]["total"] = elapsed(start_time)
    return result


@router.post("/search")
def search(repo_id: UUID, request: Request, actor: Actor, db: DB, q: Query) -> Record:
    return run_search(repo_id, request, actor, db, q)
