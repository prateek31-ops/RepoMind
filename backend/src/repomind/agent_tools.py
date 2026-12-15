"""Read-only capabilities. Scope and database connections come from the leased worker."""

import json
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from repomind.ai_store import Turn
from repomind.browsing import read_content
from repomind.config import Settings
from repomind.generation import safe
from repomind.indexing import latest_index
from repomind.intelligence import declaration, link, projection, scope, traverse
from repomind.models import File, Snapshot
from repomind.ranking import LEXICAL
from repomind.retrieval import Mode, Query, retrieve
from repomind.search_store import Document, SearchIndex
from repomind.sources import Failure
from repomind.syntax import Record, sha
from repomind.syntax_store import GraphNode, Symbol

type Name = Literal[
    "search_code",
    "inspect_snapshot",
    "find_symbol",
    "read_file",
    "read_source_range",
    "get_dependencies",
    "get_reverse_dependencies",
    "find_dependency_path",
]


class Call(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    name: Name
    query: str = Field("", max_length=1200)
    mode: Mode = "vector"
    prefix: str = Field("", max_length=256)
    file: UUID | None = None
    start: int = Field(1, ge=1, le=1048576, strict=True)
    end: int = Field(1, ge=1, le=1048576, strict=True)
    node: UUID | None = None
    target: UUID | None = None

    @model_validator(mode="after")
    def valid(self) -> "Call":
        allowed = {
            "search_code": {"query", "mode", "prefix"},
            "find_symbol": {"query"},
            "inspect_snapshot": set(),
            "read_file": {"file"},
            "read_source_range": {"file", "start", "end"},
            "get_dependencies": {"node"},
            "get_reverse_dependencies": {"node"},
            "find_dependency_path": {"node", "target"},
        }[self.name]
        required = allowed - {"mode", "prefix"}
        if (
            not required <= self.model_fields_set
            or self.model_fields_set - {"name"} - allowed
            or any(not getattr(self, k) for k in required)
        ):
            raise ValueError("Invalid arguments")
        if any(v and not safe(v) for v in (self.query, self.prefix)):
            raise ValueError("Unsafe text")
        if self.name == "find_symbol" and (
            not all(x.isidentifier() for x in self.query.split("."))
            or len(self.query) > 128
        ):
            raise ValueError("Invalid identifier")
        if not 0 <= self.end - self.start < 40:
            raise ValueError("Invalid range")
        return self


def pinned(db: Session, turn: Turn) -> tuple[Snapshot, SearchIndex]:
    snap = db.get(Snapshot, turn.snapshot_id)
    index = latest_index(db, turn.repo_id, turn.snapshot_id, turn.index_id)
    if (
        not snap
        or snap.repo_id != turn.repo_id
        or not index
        or index.configuration.get("lexical") != LEXICAL
    ):
        raise Failure("snapshot_unavailable")
    return snap, index


def excerpt(
    db: Session, cfg: Settings, snap: Snapshot, file: UUID, start: int, end: int
) -> Record:
    src = read_content(cfg, db, snap, file, 0, start)
    lines = src.text.split("\n")
    if src.text.endswith("\n"):
        lines.pop()
    count = end - start + 1
    if count < 1 or count > 40 or len(lines) < count:
        raise Failure("range_unavailable")
    body = "\n".join(lines[:count])
    if len(body.encode()) > 4096 or not safe(body) or not safe(src.path):
        raise Failure("withheld")
    return dict(
        file_id=str(file),
        path=src.path,
        start_line=start,
        end_line=end,
        digest=sha(body.encode()),
        text=body,
    )


def resolve(db: Session, cfg: Settings, snap: Snapshot, ref: Record) -> str:
    row = excerpt(
        db, cfg, snap, UUID(ref["file_id"]), ref["start_line"], ref["end_line"]
    )
    if row["digest"] != ref["digest"] or row["path"] != ref["path"]:
        raise Failure("source_mismatch")
    return str(row["text"])


def perform(
    db: Session,
    cfg: Settings,
    turn: Turn,
    call: Call,
    vector: list[float] | None = None,
) -> Record:
    """Called only in a role-checked transaction. Every lookup pins the original projection."""
    snap, index = pinned(db, turn)
    run = projection(db, snap, index.analysis_id)
    if call.name == "inspect_snapshot":
        return dict(
            commit=snap.commit_oid,
            documents=index.stats["documents"],
            files=snap.included,
        )
    if call.name == "search_code":
        if (call.mode == "keyword") != (vector is None) or len(
            call.query
        ) > cfg.search_query:
            raise Failure("query_invalid")
        q = Query(
            snapshot_id=snap.id,
            index_id=index.id,
            query=call.query,
            mode=call.mode,
            path=call.prefix,
            top_k=min(6, cfg.search_candidates),
        )
        data = retrieve(db, cfg, snap, index, q, call.mode, vector, 0)
        positions = {
            d.position: str(d.file_node)
            for d in db.scalars(
                select(Document).where(
                    Document.repo_id == turn.repo_id,
                    Document.index_id == index.id,
                    Document.position.in_([h["position"] for h in data["items"]]),
                )
            )
        }
        hits = [
            dict(
                file_id=h["file_id"],
                start_line=h["start_line"],
                end_line=h["end_line"],
                node=positions[h["position"]],
                symbol=h["symbol"],
            )
            for h in data["items"]
        ]
    elif call.name == "find_symbol":
        rows = db.execute(
            select(File.id, Symbol.start_line, Symbol.end_line, Symbol.qualified)
            .select_from(GraphNode)
            .join(File, link)
            .join(Symbol, declaration)
            .where(
                scope(run),
                File.path.startswith(turn.settings["prefix"], autoescape=True),
                or_(Symbol.name == call.query, Symbol.qualified == call.query),
            )
            .order_by(File.path, Symbol.start_line)
            .limit(5)
        )
        hits = [
            dict(file_id=str(f), start_line=a, end_line=b, symbol=name)
            for f, a, b, name in rows
        ]
    elif call.name in ("read_file", "read_source_range"):
        assert call.file
        end = call.end
        if call.name == "read_file":
            src = read_content(cfg, db, snap, call.file, 0, 1)
            end = min(16, src.end_line)
        hits = [dict(file_id=str(call.file), start_line=call.start, end_line=end)]
    else:
        assert call.node
        graph = traverse(
            cfg,
            db,
            snap,
            run,
            call.node,
            "incoming" if call.name == "get_reverse_dependencies" else "outgoing",
            "imports",
            min(cfg.graph_depth, 3 if call.target else 1),
            min(8, cfg.graph_limit),
            target=call.target,
        )
        nodes = {n["id"]: n for n in graph["nodes"]}
        paths = {n: row["path"] for n, row in nodes.items() if safe(row["path"])}
        edges = [
            dict(
                source=str(e["source"]),
                target=str(e["target"]) if e["target"] else None,
                source_path=paths.get(e["source"]),
                target_path=paths.get(e["target"]),
                kind=e["kind"],
                resolution=e["resolution"],
                line=e["evidence"]["start_line"],
            )
            for e in graph["edges"]
        ]
        return dict(
            edges=edges,
            path=list(map(str, graph["path"])),
            truncated=graph["truncated"],
            neighbors=[
                dict(
                    node=str(n),
                    file=str(row["file_id"]),
                    path=paths.get(n, ""),
                    incoming=call.name == "get_reverse_dependencies",
                )
                for n, row in nodes.items()
                if n != call.node
            ],
        )
    refs = []
    for h in hits:
        file = UUID(h["file_id"])
        try:
            row = excerpt(
                db,
                cfg,
                snap,
                file,
                h["start_line"],
                min(h["end_line"], h["start_line"] + 39),
            )
        except Failure:
            if call.name.startswith("read"):
                raise
            continue
        if h.get("symbol") and not safe(h["symbol"]):
            continue
        row.pop("text")
        node = h.get("node") or db.scalar(
            select(GraphNode.id).where(
                scope(run), GraphNode.file_id == file, GraphNode.symbol.is_(None)
            )
        )
        if node:
            refs.append(dict(row, node=str(node), symbol=h.get("symbol")))
    if len(json.dumps(refs).encode()) > min(cfg.response_bytes, 16384):
        raise HTTPException(413)
    return dict(refs=refs)
