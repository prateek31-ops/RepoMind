"""Snapshot-specific grants for the local stdio adapter."""

import re
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from repomind import intelligence
from repomind.agent_tools import Call, excerpt, perform
from repomind.ai_store import Turn
from repomind.browsing import Pinned, Repo, snapshot
from repomind.indexing import latest_index
from repomind.models import LoginSession, User
from repomind.repositories import access
from repomind.review import affected
from repomind.security import DB, Actor, audit, bind, config, digest
from repomind.sources import Failure
from repomind.syntax import Record

router = APIRouter(prefix=intelligence.router.prefix)


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fingerprint: str | None = Field(pattern="^[a-f0-9]{64}$")


def key(repo: UUID, snap: UUID, session: str) -> str:
    return f"rm:mcp:{repo}:{snap}:{session}"


@router.post("/mcp-grant")
def grant(
    request: Request, db: DB, repo: Repo, record: Pinned, actor: Actor, data: Grant
) -> Record:
    access(db, request, repo.id, actor.user.id, "manage")
    redis = request.app.state.broker
    session = actor.session.token_digest
    slot = key(repo.id, record.id, session)
    if data.fingerprint:
        index = latest_index(db, repo.id, record.id)
        if not index:
            raise HTTPException(409)
        redis.set(slot, data.fingerprint, ex=3600)
        redis.set(
            "rm:mcp-token:" + data.fingerprint, session + ":" + str(index.id), ex=3600
        )
    else:
        redis.delete(slot)
    audit(
        db,
        request,
        "mcp.issued" if data.fingerprint else "mcp.revoked",
        actor.user.id,
        repo.id,
        record.id,
    )
    db.commit()
    return dict(repository=repo.id, snapshot=record.id, active=bool(data.fingerprint))


@router.post("/mcp-call")
def invoke(
    repo_id: UUID, snapshot_id: UUID, request: Request, db: DB, body: Record
) -> Record:
    auth = re.fullmatch(
        r"Bearer (rm_[A-Za-z0-9_-]{43})", request.headers.get("authorization", "")
    )
    if not auth:
        raise HTTPException(401)
    redis = request.app.state.broker
    fp = digest(auth[1])
    raw = redis.get("rm:mcp-token:" + fp)
    if not raw:
        raise HTTPException(401)
    session, index = raw.decode().split(":")
    slot = key(repo_id, snapshot_id, session)
    if redis.get(slot) != fp.encode():
        raise HTTPException(401)
    bind(db, "session", session)
    login = db.scalar(
        select(LoginSession)
        .where(
            LoginSession.token_digest == session,
            LoginSession.expires_at > func.now(),
            LoginSession.revoked_at.is_(None),
        )
        .with_for_update(read=True)
    )
    if not login:
        raise HTTPException(401)
    bind(db, "actor", login.user_id)
    user = db.get(User, login.user_id)
    if not user or user.disabled_at:
        raise HTTPException(401)
    repo, _ = access(db, request, repo_id, user.id, "manage", lock=True)
    bind(db, "repo", repo_id)
    snap = snapshot(db, repo, snapshot_id)
    if (
        int(
            redis.eval(
                "local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],60) end; return n",
                1,
                "rm:mcp-count:" + str(user.id),
            )
        )
        > 60
    ):
        raise HTTPException(429)
    cfg = config(request)
    name = body.get("name")
    if (
        name
        not in (
            "search_code",
            "find_symbol",
            "read_source_range",
            "get_dependencies",
            "analyze_impact",
        )
        or "mode" in body
        or "prefix" in body
    ):
        raise HTTPException(422)
    try:
        if name == "analyze_impact":
            call = Call.model_validate(body | dict(name="get_dependencies"))
            idx = latest_index(db, repo_id, snapshot_id, UUID(index))
            if not idx or not call.node:
                raise HTTPException(409)
            run = intelligence.projection(db, snap, idx.analysis_id)
            graph = affected(cfg, db, snap, run, call.node)
            data = dict(items=graph["items"], truncated=graph["truncated"])
        else:
            call = Call.model_validate(
                body | ({"mode": "keyword"} if name == "search_code" else {})
            )
            if name == "read_source_range" and call.file:
                data = excerpt(db, cfg, snap, call.file, call.start, call.end)
            else:
                turn = Turn(
                    repo_id=repo_id,
                    snapshot_id=snapshot_id,
                    index_id=UUID(index),
                    settings={"prefix": ""},
                )
                data = perform(db, cfg, turn, call)
    except (ValueError, Failure) as exc:
        raise HTTPException(422) from exc
    result = dict(
        repository=repo_id, snapshot=snapshot_id, commit=snap.commit_oid, result=data
    )
    if len(intelligence.encoder.dump_json(result)) > min(cfg.response_bytes, 32768):
        raise HTTPException(413)
    if redis.get(slot) != fp.encode():
        raise HTTPException(401)
    return result
