"""Read an immutable projection under the same membership scope as its source."""

from collections import deque
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, TypeAdapter
from sqlalchemy import ColumnElement, and_, select, tuple_

from repomind.browsing import (
    Command,
    JobInfo,
    Key,
    Page,
    Pinned,
    Repo,
    Window,
    history,
    submit,
)
from repomind.config import Settings
from repomind.dependencies import IMPORTS
from repomind.models import File, Job, Snapshot
from repomind.security import DB, Actor, config
from repomind.syntax import Record
from repomind.syntax_store import Analysis, Chunk, Edge, Symbol, Unit
from repomind.syntax_store import GraphNode as Node

router = APIRouter(
    prefix="/api/v1/repositories/{repo_id}/snapshots/{snapshot_id}/analysis",
    tags=["syntax"],
)
encoder = TypeAdapter(Record)


class Analyze(BaseModel):
    model_config = ConfigDict(extra="forbid")
    retry: UUID | None = None


@router.post("", status_code=202)
def start(
    db: DB,
    request: Request,
    response: Response,
    repo: Repo,
    actor: Actor,
    record: Pinned,
    key: Key,
    body: Analyze,
) -> JobInfo:
    return submit(
        db, request, response, actor, repo, key, Command(), body.retry, record
    )


def latest(db: DB, record: Snapshot, run_id: UUID | None = None) -> Analysis | None:
    stmt = select(Analysis).where(
        Analysis.repo_id == record.repo_id, Analysis.snapshot_id == record.id
    )
    if run_id:
        stmt = stmt.where(Analysis.id == run_id)
    return db.scalar(stmt.order_by(Analysis.created_at.desc()).limit(1))


@router.get("")
def status(db: DB, repo: Repo, record: Pinned) -> Record:
    job = db.scalar(
        select(Job.id)
        .where(
            Job.repo_id == repo.id,
            Job.target_id == record.id,
            Job.search_analysis_id.is_(None),
            Job.assistant.is_(False),
        )
        .order_by(Job.generation.desc())
        .limit(1)
    )
    run = latest(db, record)
    return dict(
        job=history(db, repo, job).model_dump() if job else None,
        analysis=dict(
            id=run.id,
            snapshot_id=run.snapshot_id,
            commit_oid=record.commit_oid,
            created_at=run.created_at,
            profile=run.profile,
            versions=run.versions,
            stats=run.stats,
            fingerprint=run.fingerprint,
        )
        if run
        else None,
    )


def projection(db: DB, record: Pinned, run_id: UUID | None = None) -> Analysis:
    result = latest(db, record, run_id)
    if not result:
        raise HTTPException(404 if run_id else 409)
    return result


Run = Annotated[Analysis, Depends(projection)]


def paging(
    offset: int = Query(0, ge=0, le=1000000), limit: int = Query(25, ge=1, le=100)
) -> Window:
    return Window(offset=offset, limit=limit)


Paging = Annotated[Window, Depends(paging)]


def bounded(request: Request, rows: list[Record], window: Window) -> Page[Record]:
    remaining = config(request).response_bytes - 128
    for i, row in enumerate(rows):
        remaining -= len(encoder.dump_json(row)) + 1
        if i >= window.limit or remaining < 0:
            if not i:
                raise HTTPException(413)
            return Page(items=rows[:i], next_offset=window.offset + i)
    return Page(items=rows, next_offset=None)


def origin(record: Snapshot, node: Node, file: File) -> Record:
    return dict(
        id=node.id,
        run_id=node.analysis_id,
        repo_id=node.repo_id,
        snapshot_id=record.id,
        commit_oid=record.commit_oid,
        file_id=file.id,
        path=file.path,
        unit=node.unit,
        symbol=node.symbol,
        component=node.component,
    )


def fields(item: Symbol | Chunk) -> Record:
    return {
        c.name: getattr(item, c.name)
        for c in item.__table__.columns
        if c.name not in {"repo_id", "unit"}
    }


def scope(run: Analysis) -> ColumnElement[bool]:
    return and_(
        Node.repo_id == run.repo_id,
        Node.analysis_id == run.id,
        Node.snapshot_id == run.snapshot_id,
    )


link = and_(
    Node.repo_id == File.repo_id,
    Node.snapshot_id == File.snapshot_id,
    Node.file_id == File.id,
)
declaration = and_(
    Node.repo_id == Symbol.repo_id,
    Node.unit == Symbol.unit,
    Node.symbol == Symbol.ordinal,
)
artifact = and_(Node.repo_id == Unit.repo_id, Node.unit == Unit.key)


@router.get("/symbols")
def symbols(
    request: Request,
    db: DB,
    record: Pinned,
    run: Run,
    window: Paging,
    file_id: UUID | None = None,
    q: str = Query("", max_length=128),
    kind: str = Query("", max_length=24),
) -> Page[Record]:
    stmt = (
        select(Node, File, Symbol, Unit.language)
        .select_from(Node)
        .join(File, link)
        .join(Symbol, declaration)
        .join(Unit, artifact)
        .where(scope(run))
    )
    if file_id:
        stmt = stmt.where(Node.file_id == file_id)
    if q:
        stmt = stmt.where(Symbol.qualified.icontains(q, autoescape=True))
    if kind:
        stmt = stmt.where(Symbol.kind == kind)
    rows = db.execute(
        stmt.order_by(File.path, Node.symbol)
        .offset(window.offset)
        .limit(window.limit + 1)
    )
    return bounded(
        request,
        [
            origin(record, n, f) | fields(s) | dict(language=language)
            for n, f, s, language in rows
        ],
        window,
    )


@router.get("/chunks")
def chunks(
    request: Request,
    db: DB,
    record: Pinned,
    run: Run,
    window: Paging,
    file_id: UUID | None = None,
) -> Page[Record]:
    stmt = (
        select(Node, File, Chunk)
        .select_from(Node)
        .join(File, link)
        .join(Chunk, and_(Node.repo_id == Chunk.repo_id, Node.unit == Chunk.unit))
        .where(scope(run), Node.symbol.is_(None))
    )
    if file_id:
        stmt = stmt.where(Node.file_id == file_id)
    rows = db.execute(
        stmt.order_by(File.path, Chunk.ordinal)
        .offset(window.offset)
        .limit(window.limit + 1)
    )
    return bounded(
        request,
        [
            origin(record, n, f)
            | fields(c)
            | dict(utf8_bytes=c.end_byte - c.start_byte)
            for n, f, c in rows
        ],
        window,
    )


@router.get("/diagnostics")
def diagnostics(
    request: Request, db: DB, record: Pinned, run: Run, window: Paging
) -> Page[Record]:
    stmt = (
        select(Node, File, Unit)
        .select_from(Node)
        .join(File, link)
        .join(Unit, artifact)
        .where(scope(run), Node.symbol.is_(None), Unit.status != "parsed")
    )
    rows = db.execute(
        stmt.order_by(File.path).offset(window.offset).limit(window.limit + 1)
    )
    return bounded(
        request,
        [
            origin(record, n, f)
            | dict(language=u.language, status=u.status, diagnostics=u.diagnostics)
            for n, f, u in rows
        ],
        window,
    )


def relation(edge: Edge) -> Record:
    return dict(
        source=edge.source,
        target=edge.target,
        kind=edge.kind,
        rule=edge.rule,
        resolution=edge.resolution,
        evidence=edge.evidence,
    )


@router.get("/imports")
def imports(
    request: Request,
    db: DB,
    record: Pinned,
    run: Run,
    window: Paging,
    file_id: UUID | None = None,
    resolution: Literal[
        "exact", "heuristic", "unresolved", "external", "ambiguous", "dynamic"
    ]
    | None = None,
) -> Page[Record]:
    # Page edges before hydrating paths. A just-published run can have stale
    # planner statistics and otherwise cause repeated manifest scans.
    stmt = select(Edge).where(
        Edge.repo_id == run.repo_id, Edge.analysis_id == run.id, Edge.kind.in_(IMPORTS)
    )
    if file_id:
        stmt = stmt.where(
            Edge.source.in_(select(Node.id).where(scope(run), Node.file_id == file_id))
        )
    if resolution:
        stmt = stmt.where(Edge.resolution == resolution)
    rows = list(
        db.scalars(
            stmt.order_by(Edge.ordinal).offset(window.offset).limit(window.limit + 1)
        )
    )
    sources = {n["id"]: n for n in vertices(db, record, run, {e.source for e in rows})}
    return bounded(request, [sources[e.source] | relation(e) for e in rows], window)


def vertices(
    db: DB,
    record: Snapshot,
    run: Analysis,
    ids: set[UUID] | None = None,
    window: Window | None = None,
    files: bool = False,
    cycles: bool = False,
    file_id: UUID | None = None,
) -> list[Record]:
    stmt = select(Node, File).select_from(Node).join(File, link).where(scope(run))
    if ids is not None:
        stmt = stmt.where(Node.id.in_(ids))
    if cycles:
        stmt = stmt.where(Node.component.is_not(None))
    if files:
        stmt = stmt.where(Node.symbol.is_(None))
    if file_id:
        stmt = stmt.where(Node.file_id == file_id)
    if window:
        stmt = stmt.offset(window.offset).limit(window.limit + 1)
    rows = db.execute(stmt.order_by(File.path, Node.symbol.nulls_first())).all()
    keys = [(n.unit, n.symbol) for n, _ in rows if n.symbol is not None]
    labels = (
        {
            (s.unit, s.ordinal): (s.qualified, s.kind)
            for s in db.scalars(
                select(Symbol).where(
                    Symbol.repo_id == run.repo_id,
                    tuple_(Symbol.unit, Symbol.ordinal).in_(keys),
                )
            )
        }
        if keys
        else {}
    )
    result = []
    for n, f in rows:
        name, kind = (
            labels[n.unit, n.symbol] if n.symbol is not None else (None, "file")
        )
        result.append(origin(record, n, f) | dict(name=name, kind=kind))
    return result


@router.get("/nodes")
def nodes(
    request: Request,
    db: DB,
    record: Pinned,
    run: Run,
    window: Paging,
    files: bool = False,
    file_id: UUID | None = None,
) -> Page[Record]:
    return bounded(
        request,
        vertices(db, record, run, window=window, files=files, file_id=file_id),
        window,
    )


@router.get("/cycles")
def cycles(
    request: Request, db: DB, record: Pinned, run: Run, window: Paging
) -> Page[Record]:
    return bounded(
        request, vertices(db, record, run, window=window, cycles=True), window
    )


Direction = Literal["incoming", "outgoing"]
Kind = Literal[
    "all",
    "imports",
    "contains",
    "exports",
    "inherits",
    "implements",
    "call",
    "require",
    "reexport",
    "type_import",
    "import",
]


def traverse(
    cfg: Settings,
    db: DB,
    record: Snapshot,
    run: Analysis,
    node: UUID,
    direction: Direction,
    kind: Kind,
    depth: int,
    limit: int,
    dfs: bool = False,
    target: UUID | None = None,
) -> Record:
    if depth > cfg.graph_depth or limit > cfg.graph_limit:
        raise HTTPException(422)
    requested = {node, target} if target else {node}
    if len(vertices(db, record, run, requested)) != len(requested):
        raise HTTPException(404)
    outgoing = direction == "outgoing"
    stmt = select(Edge).where(Edge.repo_id == run.repo_id, Edge.analysis_id == run.id)
    if kind != "all":
        stmt = stmt.where(
            Edge.kind.in_(IMPORTS) if kind == "imports" else Edge.kind == kind
        )
    anchor = Edge.source if outgoing else Edge.target
    queue = deque([(node, 0)])
    parents: dict[UUID, UUID | None] = {node: None}
    seen: dict[UUID, int] = {}
    found: dict[int, Record] = {}
    truncated = False
    while queue and target not in parents:
        current, level = queue.pop() if dfs else queue.popleft()
        if level >= depth or level >= seen.get(current, depth):
            continue
        seen[current] = level
        query = stmt.where(anchor == current).order_by(Edge.ordinal).limit(limit + 1)
        for edge in db.scalars(query):
            other = edge.target if outgoing else edge.source
            if edge.ordinal not in found and (
                len(found) >= limit
                or (other and other not in parents and len(parents) >= limit)
            ):
                truncated = True
                break
            found[edge.ordinal] = relation(edge)
            if other and (
                other not in parents or (dfs and level + 1 < seen.get(other, depth))
            ):
                parents.setdefault(other, current)
                queue.append((other, level + 1))
        if truncated:
            break
    path: list[UUID] = []
    cursor = target if target in parents else None
    while cursor:
        path.append(cursor)
        cursor = parents[cursor]
    result = dict(
        run_id=run.id,
        nodes=vertices(db, record, run, set(parents)),
        edges=list(found.values()),
        truncated=truncated,
        path=path[::-1],
    )
    if len(encoder.dump_json(result)) > cfg.response_bytes:
        raise HTTPException(413)
    return result


@router.get("/graph")
def graph(
    request: Request,
    db: DB,
    record: Pinned,
    run: Run,
    node: UUID,
    direction: Direction = "outgoing",
    kind: Kind = "imports",
    depth: int = Query(1, ge=1),
    limit: int = Query(20, ge=1),
    order: Literal["bfs", "dfs"] = "bfs",
) -> Record:
    return traverse(
        config(request),
        db,
        record,
        run,
        node,
        direction,
        kind,
        depth,
        limit,
        order == "dfs",
    )


@router.get("/path")
def route(
    request: Request,
    db: DB,
    record: Pinned,
    run: Run,
    node: UUID,
    target: UUID,
    direction: Direction = "outgoing",
    kind: Kind = "imports",
    depth: int = Query(3, ge=1),
    limit: int = Query(40, ge=1),
) -> Record:
    return traverse(
        config(request),
        db,
        record,
        run,
        node,
        direction,
        kind,
        depth,
        limit,
        target=target,
    )
