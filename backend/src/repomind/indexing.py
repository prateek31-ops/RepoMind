"""Build a commit-specific search corpus with no transaction held during inference."""

import json
from collections import defaultdict
from datetime import timedelta
from time import monotonic
from uuid import UUID

from sqlalchemy import Engine, insert, select
from sqlalchemy.orm import Session

from repomind.analysis import cached, fingerprint
from repomind.config import Settings
from repomind.embeddings import (
    Local,
    Provider,
    assemble,
    check_inputs,
    checked,
    configuration,
    key,
)
from repomind.ingestion import LEASE, LostLease, finish, now, transaction
from repomind.models import Attempt, Content, File, Job, Snapshot
from repomind.ranking import LEXICAL, terms, test_path
from repomind.search_store import Document, Embedding, Posting, SearchIndex
from repomind.sources import Failure
from repomind.syntax import Record, detect, sha
from repomind.syntax_store import GraphNode


def latest_index(
    db: Session, repo: UUID, snapshot: UUID | None, identifier: UUID | None = None
) -> SearchIndex | None:
    stmt = select(SearchIndex).where(
        SearchIndex.repo_id == repo, SearchIndex.snapshot_id == snapshot
    )
    if identifier:
        stmt = stmt.where(SearchIndex.id == identifier)
    return db.scalar(stmt.order_by(SearchIndex.created_at.desc()).limit(1))


def corpus(
    db: Session, job: Job, cap: int, profile: str
) -> tuple[list[Record], dict[str, str], dict[str, dict[str, int]]]:
    repo = job.repo_id
    files = list(
        db.scalars(
            select(File).where(File.repo_id == repo, File.snapshot_id == job.target_id)
        )
    )
    files.sort(key=lambda f: f.path)
    nodes = {
        (n.file_id, n.symbol): n
        for n in db.scalars(
            select(GraphNode).where(
                GraphNode.repo_id == repo,
                GraphNode.snapshot_id == job.target_id,
                GraphNode.analysis_id == job.search_analysis_id,
            )
        )
    }
    units = cached(db, repo, {n.unit for n in nodes.values()})
    content = {
        digest: body
        for digest, body in db.execute(
            select(Content.digest, Content.data).where(
                Content.repo_id == repo, Content.digest.in_({f.digest for f in files})
            )
        )
    }
    docs: list[Record] = []
    inputs: dict[str, str] = {}
    postings: dict[str, dict[str, int]] = defaultdict(dict)
    volume = 0
    for file in files:
        root = nodes[file.id, None]
        unit = units[root.unit]
        language = detect(file.path)
        for chunk in unit.chunks:
            if len(docs) >= cap:
                raise Failure("search_limit")
            position = len(docs)
            data = content[file.digest][chunk["start_byte"] : chunk["end_byte"]]
            if sha(data) != chunk["fingerprint"]:
                raise Failure("source_mismatch")
            source = data.decode()
            ordinal = chunk["symbol"]
            owner = nodes[file.id, ordinal].id if ordinal is not None else None
            symbol = unit.symbols[ordinal] if ordinal is not None else {}
            name = symbol.get("qualified")
            doc = symbol.get("documentation")
            value = assemble(
                job.search_kind or "lexical", source, file.path, language, name, doc
            )
            check_inputs([value])
            counts = terms(source, file.path, name, doc)
            volume += len(counts)
            if volume > 240000:
                raise Failure("posting_limit")
            for term, tf in counts.items():
                postings[term][str(position)] = tf
            if len(postings) > 60000:
                raise Failure("posting_limit")
            embedding = None
            if job.search_kind != "lexical":
                embedding = key(profile, value)
                inputs[embedding] = value
            docs.append(
                dict(
                    repo_id=repo,
                    index_id=job.id,
                    snapshot_id=job.target_id,
                    file_id=file.id,
                    file_node=root.id,
                    owner=owner,
                    unit=root.unit,
                    ordinal=chunk["ordinal"],
                    position=position,
                    embedding=embedding,
                    length=max(1, sum(counts.values())),
                    path=file.path,
                    language=language,
                    symbol=name,
                    kind=symbol.get("kind"),
                    is_test=test_path(file.path),
                    digest=chunk["fingerprint"],
                    **{
                        k: chunk[k]
                        for k in ("start_byte", "end_byte", "start_line", "end_line")
                    },
                )
            )
    return docs, inputs, postings


def publish(
    db: Session,
    index: SearchIndex,
    docs: list[Record],
    vectors: list[Record],
    postings: dict[str, dict[str, int]],
) -> None:
    db.add(index)
    db.flush()
    rows = [
        dict(repo_id=index.repo_id, index_id=index.id, term=t, counts=n)
        for t, n in postings.items()
    ]
    for model, items in ((Embedding, vectors), (Document, docs), (Posting, rows)):
        for start in range(0, len(items), 200):
            db.execute(
                insert(model).execution_options(render_nulls=True),
                items[start : start + 200],
            )


def build_index(
    engine: Engine, cfg: Settings, job: Job, provider: Provider | None = None
) -> None:
    start = monotonic()
    model = provider or Local(cfg.embed_timeout)
    assert job.search_kind and job.target_id and job.search_analysis_id
    config = configuration(job.search_kind, cfg.embed_tokens, model.revision)
    profile = fingerprint(config)
    repo = job.repo_id
    with transaction(engine, job.id, job.attempt) as (db, work, _):
        docs, inputs, postings = corpus(db, job, cfg.search_chunks, profile)
        previous = latest_index(db, repo, job.target_id)
        if previous is None:
            snap = db.get_one(Snapshot, job.target_id)
            previous = latest_index(db, repo, snap.previous_id)
        keys = set(inputs)
        old = (
            set(
                db.scalars(
                    select(Document.embedding).where(
                        Document.repo_id == repo,
                        Document.index_id == previous.id,
                        Document.embedding.is_not(None),
                    )
                )
            )
            if previous
            else set()
        )
        saved = {
            r.fingerprint: r.windows
            for r in db.execute(
                select(Embedding.fingerprint, Embedding.windows).where(
                    Embedding.repo_id == repo,
                    Embedding.profile == profile,
                    Embedding.fingerprint.in_(keys),
                )
            )
        }
        todo = sorted(keys - saved.keys())
        work.total = len(docs)
        work.state = "embedding" if todo else "indexing"
        work.lease_until = now() + timedelta(seconds=LEASE)
        work.due = work.lease_until
    timings = {"corpus": (monotonic() - start) * 1000}
    stage = monotonic()
    vectors: list[Record] = []
    calls = batches = 0
    windows = dict(saved)

    def deadline() -> None:
        if monotonic() - start >= min(cfg.search_seconds, cfg.ingestion_seconds):
            raise Failure("timeout")

    for first in range(0, len(todo), cfg.embed_batch):
        deadline()
        batch = todo[first : first + cfg.embed_batch]
        with transaction(engine, job.id, job.attempt) as (_, work, _repo):
            work.done = sum(d["embedding"] in windows for d in docs)
            work.lease_until = now() + timedelta(seconds=LEASE)
            work.due = work.lease_until
        try:
            encoded = checked(
                model.encode([inputs[k] for k in batch], cfg.embed_tokens), len(batch)
            )
        except Failure:
            with transaction(engine, job.id, job.attempt) as (db, work, _repo):
                db.get_one(Attempt, (repo, job.id, job.attempt)).embedding_stats = dict(
                    generated=len(vectors),
                    reused=len(docs) - len(todo),
                    invalidated=len(old - keys),
                    failed=len(batch),
                    inference_calls=calls,
                )
            raise
        calls += encoded.calls
        batches += 1
        for k, row in zip(batch, encoded.rows, strict=True):
            windows[k] = row["windows"]
            vectors.append(
                dict(
                    repo_id=repo,
                    fingerprint=k,
                    profile=profile,
                    value=json.dumps(row["value"]),
                    tokens=row["tokens"],
                    windows=row["windows"],
                )
            )
    deadline()
    timings["embedding"] = (monotonic() - stage) * 1000
    if windows.keys() != keys:
        raise Failure("incomplete_index")
    fields = (
        "path",
        "unit",
        "ordinal",
        "embedding",
        "length",
        "digest",
        "symbol",
        "kind",
        "language",
        "start_byte",
        "end_byte",
    )
    checksum = fingerprint(
        [LEXICAL, profile, [[d[k] for k in fields] for d in docs], postings]
    )
    stats = dict(
        documents=len(docs),
        terms=len(postings),
        avg_length=sum(d["length"] for d in docs) / max(1, len(docs)),
        semantic=job.search_kind != "lexical",
        generated=len(vectors),
        reused=(len(docs) - len(vectors)) if keys else 0,
        invalidated=len(old - keys),
        failed=0,
        batches=batches,
        inference_calls=calls,
        split_inputs=sum(v > 1 for v in windows.values()),
        windows=sum(windows.values()),
    )
    with transaction(engine, job.id, job.attempt) as (_, work, _repo):
        work.done = work.total or 0
        work.state = "finalizing"
        work.lease_until = now() + timedelta(seconds=LEASE)
        work.due = work.lease_until
    stage = monotonic()
    with transaction(engine, job.id, job.attempt) as (db, work, _):
        index = SearchIndex(
            id=job.id,
            repo_id=repo,
            snapshot_id=job.target_id,
            analysis_id=job.search_analysis_id,
            profile=profile,
            fingerprint=checksum,
            configuration=dict(**config, lexical=LEXICAL),
            stats=stats,
        )
        publish(db, index, docs, vectors, postings)
        deadline()
        if not work.lease_until or work.lease_until <= now():
            raise LostLease
        timings["publish"] = (monotonic() - stage) * 1000
        attempt = db.get_one(Attempt, (repo, job.id, job.attempt))
        attempt.timings_ms = timings
        attempt.embedding_stats = {
            k: int(stats[k])
            for k in ("generated", "reused", "invalidated", "failed", "inference_calls")
        }
        work.snapshot_id = job.target_id
        work.cache_hit = bool(keys and not todo)
        finish(db, work, "completed")
