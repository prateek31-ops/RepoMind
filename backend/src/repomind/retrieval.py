"""Filtered exact retrieval. No global top-K or cross-repository statistics."""

import json
from collections import defaultdict
from time import monotonic
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator
from sqlalchemy import cast, or_, select, true
from sqlalchemy.orm import Session

from repomind.config import Settings
from repomind.models import Content, File, Snapshot
from repomind.ranking import bm25, fusion, order, tokens
from repomind.search_store import Document as D
from repomind.search_store import Embedding, Posting, SearchIndex, Vector
from repomind.sources import Failure
from repomind.syntax import Record, sha
from repomind.syntax_store import Edge

type Mode = Literal["keyword", "vector", "hybrid", "dependency_hybrid"]


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    snapshot_id: UUID
    index_id: UUID | None = None
    query: str = Field(min_length=1, max_length=2000)
    mode: Mode = "hybrid"
    fallback: StrictBool = False
    top_k: int = Field(10, ge=1, le=50)
    candidates: int | None = Field(None, ge=1, le=150)
    rrf: int | None = Field(None, ge=1, le=200)
    path: str = Field("", max_length=1024)
    languages: list[
        Literal["python", "javascript", "jsx", "typescript", "tsx", "text"]
    ] = Field(default_factory=list, max_length=6)
    kinds: list[str] = Field(default_factory=list, max_length=16)
    include_tests: bool = True

    @field_validator("query")
    @classmethod
    def term_budget(cls, value: str) -> str:
        if len(set(tokens(value))) > 128:
            raise ValueError("query_limit")
        return value


def filters(run: SearchIndex, q: Query) -> list[Any]:
    clauses: list[Any] = [
        D.repo_id == run.repo_id,
        D.index_id == run.id,
        D.snapshot_id == run.snapshot_id,
    ]
    if q.path:
        clauses.append(D.path.startswith(q.path, autoescape=True))
    if q.languages:
        clauses.append(D.language.in_(q.languages))
    if q.kinds:
        clauses.append(D.kind.in_(q.kinds))
    if not q.include_tests:
        clauses.append(D.is_test.is_(False))
    return clauses


def lexical(
    db: Session, run: SearchIndex, query: str, docs: dict[int, D]
) -> dict[int, float]:
    words = sorted(set(tokens(query)))
    scores: dict[int, float] = defaultdict(float)
    postings = db.scalars(
        select(Posting.counts)
        .where(
            Posting.repo_id == run.repo_id,
            Posting.index_id == run.id,
            Posting.term.in_(words),
        )
        .order_by(Posting.term)
    )
    for counts in postings:
        for position, tf in counts.items():
            i = int(position)
            if i in docs:
                scores[i] += bm25(
                    tf,
                    len(counts),
                    docs[i].length,
                    run.stats["documents"],
                    run.stats["avg_length"],
                )
    return dict(scores)


def dense(
    db: Session, run: SearchIndex, q: Query, vector: list[float], cap: int
) -> dict[int, float]:
    # Each occurrence has at most one compatible vector. Keep the inner
    # lookup parameterized even when statistics lag a bulk publication.
    lookup = (
        select(Embedding.value)
        .where(
            Embedding.repo_id == run.repo_id,
            Embedding.fingerprint == D.embedding,
            Embedding.profile == run.profile,
        )
        .limit(1)
        .lateral()
    )
    distance = lookup.c.value.op("<=>")(cast(json.dumps(vector), Vector()))
    stmt = (
        select(D.position, distance.label("distance"))
        .select_from(D)
        .join(lookup, true())
        .where(*filters(run, q))
        .order_by(distance, D.position)
        .limit(cap)
    )
    return {pos: 1.0 - float(value) for pos, value in db.execute(stmt)}


def expand(
    db: Session, run: SearchIndex, docs: dict[int, D], seeds: list[int], budget: int
) -> dict[int, Record]:
    if not budget or not seeds:
        return {}
    by_node: dict[UUID, list[int]] = defaultdict(list)
    by_file: dict[UUID, list[int]] = defaultdict(list)
    for i, d in docs.items():
        if d.owner:
            by_node[d.owner].append(i)
        by_file[d.file_node].append(i)
    reasons: dict[int, Record] = {}
    for i in seeds:
        seed = docs[i]
        anchors = {seed.file_node}
        if seed.owner:
            anchors.add(seed.owner)
        stmt = (
            select(Edge)
            .where(
                Edge.repo_id == run.repo_id,
                Edge.analysis_id == run.analysis_id,
                Edge.target.is_not(None),
                or_(Edge.source.in_(anchors), Edge.target.in_(anchors)),
            )
            .order_by(Edge.resolution, Edge.ordinal)
            .limit(budget)
        )
        for edge in db.scalars(stmt):
            outgoing = edge.source in anchors
            other = edge.target if outgoing else edge.source
            if not other or other in anchors:
                continue
            # Structural edges must actually touch this declaration. A file's
            # entire symbol table is not a sibling list for every seed.
            if (
                edge.kind in ("contains", "exports")
                and seed.owner
                and seed.owner not in (edge.source, edge.target)
            ):
                continue
            matches = by_node.get(other) or by_file.get(other, [])
            if not matches:
                continue
            name = edge.evidence.get("name")
            target = next(
                (
                    j
                    for j in matches
                    if (outgoing and name and docs[j].symbol == name)
                    or (
                        not outgoing
                        and docs[j].start_byte
                        <= edge.evidence["start_byte"]
                        < docs[j].end_byte
                    )
                ),
                matches[0],
            )
            if target != i:
                reasons.setdefault(
                    target,
                    dict(
                        seed=i,
                        seed_path=seed.path,
                        seed_line=seed.start_line,
                        direction="outgoing" if outgoing else "incoming",
                        kind=edge.kind,
                        resolution=edge.resolution,
                        rule=edge.rule,
                        source_line=edge.evidence["start_line"],
                    ),
                )
            if len(reasons) >= budget:
                return reasons
        for j in (i - 1, i + 1):
            if (
                j in docs
                and docs[j].file_id == seed.file_id
                and seed.owner
                and seed.owner == docs[j].owner
            ):
                reasons.setdefault(
                    j,
                    dict(
                        seed=i,
                        seed_path=seed.path,
                        seed_line=seed.start_line,
                        kind="same_symbol",
                        direction="adjacent",
                        resolution="exact",
                        rule="chunk_order",
                    ),
                )
                if len(reasons) >= budget:
                    return reasons
    return reasons


def elapsed(start: float) -> float:
    return round((monotonic() - start) * 1000, 3)


def retrieve(
    db: Session,
    cfg: Settings,
    snap: Snapshot,
    run: SearchIndex,
    q: Query,
    mode: Mode,
    vector: list[float] | None,
    embedding_ms: float,
) -> Record:
    cap = q.candidates or cfg.search_candidates
    constant = q.rrf or cfg.search_rrf
    t = monotonic()
    docs = {
        d.position: d
        for d in db.scalars(select(D).where(*filters(run, q)).order_by(D.position))
    }
    lex = lexical(db, run, q.query, docs) if mode != "vector" else {}
    sem = dense(db, run, q, vector, cap) if vector is not None else {}
    timing = {"query_embedding": embedding_ms, "retrieval": elapsed(t)}
    t = monotonic()
    left = order(lex, cap)
    right = order(sem, cap)
    branches = [(left, 1.0), (right, 1.0)]
    ranks = [{i: r for r, i in enumerate(ids, 1)} for ids, _ in branches]
    scores = (
        lex
        if mode == "keyword"
        else sem
        if mode == "vector"
        else fusion(branches, constant)
    )
    baseline = order(scores, cap)
    timing["fusion"] = elapsed(t)
    t = monotonic()
    reasons = (
        expand(
            db, run, docs, baseline[:5], min(cfg.search_neighbors, cfg.graph_limit, cap)
        )
        if mode == "dependency_hybrid"
        else {}
    )
    timing["expansion"] = elapsed(t)
    if reasons:
        t = monotonic()
        scores = fusion([*branches, (list(reasons), 0.5)], constant)
        timing["fusion"] += elapsed(t)
    top = order(scores, min(q.top_k, cap))
    t = monotonic()
    ids = {docs[i].file_id for i in top}
    sources = {
        file_id: data
        for file_id, data in db.execute(
            select(File.id, Content.data)
            .join(
                Content,
                (File.repo_id == Content.repo_id) & (Content.digest == File.digest),
            )
            .where(
                File.repo_id == run.repo_id,
                File.snapshot_id == snap.id,
                File.id.in_(ids),
            )
        )
    }
    remaining = min(cfg.search_context, cfg.response_bytes)
    wire = cfg.response_bytes - 1500
    hits: list[Record] = []
    for i in top:
        d = docs[i]
        raw = sources[d.file_id][d.start_byte : d.end_byte]
        if sha(raw) != d.digest:
            raise Failure("source_mismatch")
        hit = dict(
            rank=len(hits) + 1,
            repo_id=str(run.repo_id),
            snapshot_id=str(snap.id),
            commit_oid=snap.commit_oid,
            file_id=str(d.file_id),
            path=d.path,
            language=d.language,
            chunk_id=f"{d.file_id}:{d.unit}:{d.ordinal}",
            position=i,
            ordinal=d.ordinal,
            symbol=d.symbol,
            kind=d.kind,
            start_byte=d.start_byte,
            end_byte=d.end_byte,
            start_line=d.start_line,
            end_line=d.end_line,
            digest=d.digest,
            excerpt=raw.decode(),
            mode=mode,
            score=scores[i],
            bm25=lex.get(i),
            cosine=sem.get(i),
            keyword_rank=ranks[0].get(i),
            vector_rank=ranks[1].get(i),
            graph=reasons.get(i),
        )
        remaining -= len(raw)
        wire -= len(json.dumps(hit, ensure_ascii=False).encode()) + 1
        if remaining < 0 or wire < 0:
            break
        hits.append(hit)
    timing["evidence"] = elapsed(t)
    return dict(
        requested=q.mode,
        mode=mode,
        index_id=run.id,
        analysis_id=run.analysis_id,
        items=hits,
        timings_ms=timing,
        candidates=cap,
        rrf=constant,
        context_limited=len(hits) < len(top),
    )
