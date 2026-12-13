"""Build a syntax projection independently of the source publication transaction."""

import hashlib
import json
from collections import Counter
from dataclasses import asdict, fields
from datetime import timedelta
from importlib.metadata import version
from time import monotonic
from uuid import UUID, uuid5

from sqlalchemy import Engine, insert, select
from sqlalchemy.orm import Session

from repomind.config import Settings
from repomind.dependencies import Link, Vertex, components, resolve
from repomind.ingestion import LEASE, LostLease, finish, now, transaction
from repomind.models import Attempt, Change, Content, File, Job, Repository
from repomind.parser_pool import ParserProcess
from repomind.sources import Failure
from repomind.syntax import GRAMMARS, Extraction, Limits, Record, detect
from repomind.syntax_store import Analysis, Chunk, Edge, GraphNode, Symbol, Unit

VERSIONS = {
    pkg: version(pkg)
    for pkg in (
        "tree-sitter",
        "tree-sitter-python",
        "tree-sitter-javascript",
        "tree-sitter-typescript",
    )
}
VERSIONS.update(extractor="1", chunker="utf8-bytes-v1", resolver="1")


def fingerprint(obj: object) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def profile(limits: Limits) -> str:
    return fingerprint(
        [{k: v for k, v in VERSIONS.items() if k != "resolver"}, asdict(limits)]
    )


def identity(digest: str, language: str, revision: str) -> str:
    return fingerprint([digest, language, revision])


def cached(db: Session, repo: UUID, keys: set[str]) -> dict[str, Extraction]:
    found = {}
    for row in db.scalars(select(Unit).where(Unit.repo_id == repo, Unit.key.in_(keys))):
        found[row.key] = Extraction(row.status, row.diagnostics, refs=row.refs)
    if found:
        for model in (Symbol, Chunk):
            stmt = (
                select(model)
                .where(model.repo_id == repo, model.unit.in_(found.keys()))
                .order_by(model.unit, model.ordinal)
            )
            for entry in db.scalars(stmt):
                data = {
                    k: v
                    for k, v in vars(entry).items()
                    if k not in {"unit", "repo_id", "_sa_instance_state"}
                }
                assert isinstance(entry, (Symbol, Chunk))
                unit = found[entry.unit]
                (unit.symbols if isinstance(entry, Symbol) else unit.chunks).append(
                    data
                )
    return found


def store(
    db: Session,
    run: Analysis,
    units: list[Record],
    symbols: list[Record],
    chunks: list[Record],
    nodes: list[Record],
    edges: list[Record],
) -> None:
    db.add(run)
    db.flush()
    for model, rows in (
        (Unit, units),
        (Symbol, symbols),
        (Chunk, chunks),
        (GraphNode, nodes),
        (Edge, edges),
    ):
        for start in range(0, len(rows), 250):
            db.execute(
                insert(model).execution_options(render_nulls=True),
                rows[start : start + 250],
            )


def project(
    job: Job,
    files: dict[str, File],
    artifacts: dict[str, Extraction],
    keys: dict[str, str],
    links: list[Link],
) -> tuple[list[Record], list[Record], int]:
    labels = components(links)
    ids: dict[Vertex, UUID] = {}
    nodes: list[Record] = []
    edges: list[Record] = []
    for path, item in artifacts.items():
        for ordinal in [None, *range(len(item.symbols))]:
            vertex = (path, ordinal)
            node = uuid5(job.id, str(files[path].id) + ":" + str(ordinal))
            ids[vertex] = node
            nodes.append(
                dict(
                    repo_id=job.repo_id,
                    snapshot_id=job.target_id,
                    analysis_id=job.id,
                    file_id=files[path].id,
                    id=node,
                    unit=keys[path],
                    symbol=ordinal,
                    component=labels.get(vertex),
                )
            )
    for i, link in enumerate(links):
        edges.append(
            dict(
                repo_id=job.repo_id,
                analysis_id=job.id,
                ordinal=i,
                source=ids[link.source],
                target=ids[link.target] if link.target else None,
                kind=link.kind,
                resolution=link.resolution,
                rule=link.rule,
                evidence=link.evidence,
            )
        )
    return nodes, edges, len(set(labels.values()))


def analyze(engine: Engine, cfg: Settings, job: Job, repo: Repository) -> None:
    start = monotonic()
    limits = Limits(**{f.name: getattr(cfg, f.name) for f in fields(Limits)})
    revision = profile(limits)
    with transaction(engine, job.id, job.attempt) as (db, work, _):
        files = {
            f.path: f
            for f in db.scalars(
                select(File)
                .where(File.repo_id == repo.id, File.snapshot_id == job.target_id)
                .order_by(File.path)
            )
        }
        work.total = len(files)
        changes = Counter(
            db.scalars(
                select(Change.kind).where(
                    Change.repo_id == repo.id, Change.snapshot_id == job.target_id
                )
            )
        )
        keys = {
            path: identity(f.digest, detect(path), revision)
            for path, f in files.items()
        }
        cache = cached(db, repo.id, set(keys.values()))
        needed = {
            f.digest
            for path, f in files.items()
            if keys[path] not in cache or path == "tsconfig.json"
        }
        bodies = {
            r.digest: r.data
            for r in db.execute(
                select(Content.digest, Content.data).where(
                    Content.repo_id == repo.id, Content.digest.in_(needed)
                )
            )
        }
    stats: Counter[str] = Counter(
        files=len(files),
        parsed=0,
        reused=0,
        invalidated=0,
        recomputed=len(files),
        deleted=changes["deleted"],
        renamed=changes["renamed"],
        symbols=0,
        chunks=0,
        parser_bytes=0,
        chunk_bytes=limits.chunk_bytes,
    )
    units: list[Record] = []
    symbols: list[Record] = []
    chunks: list[Record] = []
    artifacts: dict[str, Extraction] = {}
    digests: dict[str, str] = {}
    stage = last = monotonic()
    timings = {"load": (stage - start) * 1000}
    volume = 0
    with ParserProcess(limits) as parser:
        for i, (path, file) in enumerate(files.items()):
            if monotonic() - last > 3:
                with transaction(engine, job.id, job.attempt) as (_, work, _repo):
                    work.done = i
                    work.lease_until = now() + timedelta(seconds=LEASE)
                    work.due = work.lease_until
                last = monotonic()
            key = keys[path]
            lang = detect(path)
            if key in cache:
                stats["reused"] += 1
                result = cache[key]
            else:
                data = bodies[file.digest]
                if len(data) > limits.parse_bytes:
                    result = Extraction("limited", [{"code": "size_limit"}])
                else:
                    result = parser.run(lang, data)
                    if lang in GRAMMARS:
                        stats["parsed"] += 1
                        stats["parser_bytes"] += len(data)
                cache[key] = result
                units.append(
                    dict(
                        repo_id=repo.id,
                        key=key,
                        digest=file.digest,
                        language=lang,
                        profile=revision,
                        status=result.status,
                        diagnostics=result.diagnostics,
                        refs=result.refs,
                    )
                )
                symbols.extend(
                    dict(repo_id=repo.id, unit=key, **s) for s in result.symbols
                )
                chunks.extend(
                    dict(repo_id=repo.id, unit=key, **c) for c in result.chunks
                )
            artifacts[path] = result
            stats["symbols"] += len(result.symbols)
            stats["chunks"] += len(result.chunks)
            if result.status != "parsed":
                stats[result.status] += 1
            volume += len(json.dumps(vars(result)))
            if (
                volume > 12 << 20
                or stats["symbols"] > cfg.analysis_edges
                or stats["chunks"] > 20000
            ):
                raise Failure("artifact_limit")
            digests[path] = fingerprint([file.digest, lang, vars(result)])
    timings["extraction"] = (monotonic() - stage) * 1000
    with transaction(engine, job.id, job.attempt) as (db, work, _):
        work.state = "resolving"
        work.done = len(files)
        # Prior paths whose artifact identity is no longer valid, including removals.
        previous = db.scalar(
            select(Analysis)
            .where(Analysis.repo_id == repo.id, Analysis.snapshot_id == job.target_id)
            .order_by(Analysis.created_at.desc())
            .limit(1)
        )
        if not previous:
            from repomind.models import Snapshot

            record = db.get_one(Snapshot, job.target_id)
            previous = db.scalar(
                select(Analysis)
                .where(
                    Analysis.repo_id == repo.id,
                    Analysis.snapshot_id == record.previous_id,
                )
                .order_by(Analysis.created_at.desc())
                .limit(1)
            )
        if previous:
            prior = db.execute(
                select(File.path, GraphNode.unit)
                .join(
                    GraphNode,
                    (GraphNode.file_id == File.id)
                    & (GraphNode.repo_id == File.repo_id)
                    & (GraphNode.snapshot_id == File.snapshot_id),
                )
                .where(
                    GraphNode.repo_id == repo.id,
                    GraphNode.snapshot_id == previous.snapshot_id,
                    GraphNode.analysis_id == previous.id,
                    GraphNode.symbol.is_(None),
                )
            )
            stats["invalidated"] = sum(keys.get(path) != unit for path, unit in prior)
    stage = monotonic()
    config = bodies[files["tsconfig.json"].digest] if "tsconfig.json" in files else b""
    links = resolve(artifacts, config, cfg.analysis_edges)
    nodes, edges, cycles = project(job, files, artifacts, keys, links)
    stats.update(dict(edges=len(edges), cycles=cycles, nodes=len(nodes)))
    stats.update(link.resolution for link in links)
    result_hash = fingerprint(
        [VERSIONS, revision, digests, [vars(link) for link in links]]
    )
    timings["resolution"] = (monotonic() - stage) * 1000
    with transaction(engine, job.id, job.attempt) as (_, work, _repo):
        work.state = "finalizing"
        work.lease_until = now() + timedelta(seconds=LEASE)
        work.due = work.lease_until
    stage = monotonic()
    with transaction(engine, job.id, job.attempt) as (db, work, _):
        run = Analysis(
            id=job.id,
            repo_id=repo.id,
            snapshot_id=job.target_id,
            profile=revision,
            fingerprint=result_hash,
            versions=VERSIONS,
            stats=dict(stats),
        )
        store(db, run, units, symbols, chunks, nodes, edges)
        if not work.lease_until or work.lease_until <= now():
            raise LostLease
        timings["publish"] = (monotonic() - stage) * 1000
        attempt = db.get_one(Attempt, (repo.id, job.id, job.attempt))
        attempt.timings_ms = timings
        work.snapshot_id = job.target_id
        work.cache_hit = not units
        finish(db, work, "completed")
