"""Read-only comparison of two authorized projections or an in-memory proposal."""

from dataclasses import fields
from pathlib import PurePosixPath
from threading import BoundedSemaphore
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import select

from repomind import intelligence as graph
from repomind.analysis import cached
from repomind.browsing import Pinned, Repo, scope, snapshot
from repomind.config import Settings
from repomind.manifest import Artifact, changes
from repomind.models import Content, File, Snapshot
from repomind.parser_pool import ParserProcess
from repomind.patches import MAX_BYTES, MAX_FILES, apply_patch
from repomind.ranking import test_path
from repomind.review_rules import Document, explain, finding, inspect_change, symbols
from repomind.security import DB, config, current
from repomind.sources import Failure
from repomind.syntax import Extraction, Limits, Record, detect, sha
from repomind.syntax_store import Analysis, GraphNode

router = APIRouter(prefix=graph.router.prefix, tags=["review"])
slot = BoundedSemaphore(1)


class Comparison(BaseModel):
    model_config = ConfigDict(extra="forbid")
    head: UUID | None = None
    patch: str | None = Field(None, min_length=1, max_length=49152)
    ai: StrictBool = False


def files(db: DB, record: Snapshot) -> dict[str, File]:
    return {
        f.path: f
        for f in db.scalars(
            select(File).where(
                File.repo_id == record.repo_id, File.snapshot_id == record.id
            )
        )
    }


def artifacts(items: dict[str, File]) -> dict[str, Artifact]:
    return {p: Artifact(f.oid, f.digest, f.size) for p, f in items.items()}


def read(db: DB, item: File) -> str:
    if item.size > MAX_BYTES:
        raise HTTPException(413)
    raw = db.scalar(
        select(Content.data).where(
            Content.repo_id == item.repo_id, Content.digest == item.digest
        )
    )
    if raw is None:
        raise HTTPException(409)
    return bytes(raw).decode()


def document(db: DB, run: Analysis, item: File) -> tuple[Document, UUID]:
    node = db.scalar(
        select(GraphNode).where(
            graph.scope(run), GraphNode.file_id == item.id, GraphNode.symbol.is_(None)
        )
    )
    if node is None:
        raise HTTPException(409)
    return Document(
        item.path,
        read(db, item),
        cached(db, item.repo_id, {node.unit})[node.unit],
        item.snapshot_id,
        item.id,
    ), node.id


def affected(
    cfg: Settings, db: DB, record: Snapshot, run: Analysis, root: UUID
) -> Record:
    depth = min(4, cfg.graph_depth)
    data = graph.traverse(
        cfg,
        db,
        record,
        run,
        root,
        "incoming",
        "imports",
        depth,
        min(40, cfg.graph_limit),
    )
    nodes = {n["id"]: n for n in data["nodes"]}
    # traverse emits edges in BFS order. Retain one shortest explanation per importer.
    paths: dict[UUID, list[UUID]] = {root: [root]}
    exact = {root: True}
    lines = {}
    for edge in data["edges"]:
        parent, child = edge["target"], edge["source"]
        if child not in paths:
            paths[child] = [*paths[parent], child]
            exact[child] = exact[parent] and edge["resolution"] == "exact"
            lines[child] = edge["evidence"]["start_line"]
    items = [
        dict(
            path=nodes[k]["path"],
            file=nodes[k]["file_id"],
            line=lines[k],
            snapshot=record.id,
            via=[nodes[i]["path"] for i in chain],
            direct=len(chain) == 2,
            test=test_path(nodes[k]["path"]),
            exact=exact[k],
        )
        for k, chain in paths.items()
        if k != root
    ]
    return dict(
        root=root,
        snapshot=record.id,
        items=items,
        nodes=data["nodes"],
        edges=data["edges"],
        truncated=data["truncated"] or any(len(p) > depth for p in paths.values()),
    )


def attach_imports(
    db: DB,
    items: dict[str, File],
    graph_data: Record,
    issues: list[Record],
    edits: list[Record],
) -> None:
    """Attach an actual named importer to a potential contract regression."""
    nodes = {n["id"]: n for n in graph_data["nodes"]}
    names = {s["before"]["line"]: s["name"] for s in edits if s["before"]}
    sources: dict[str, Document] = {}
    for issue in issues:
        if issue["category"] != "interface":
            continue
        name = names[issue["evidence"][0]["line"]]
        for edge in graph_data["edges"]:
            ev = edge["evidence"]
            if edge["target"] != graph_data["root"] or ev.get("name") != name:
                continue
            f = items[nodes[edge["source"]]["path"]]
            if f.size > 65536 or len(sources) >= 4:
                continue
            if f.path not in sources:
                sources[f.path] = Document(
                    f.path, read(db, f), Extraction(), f.snapshot_id, f.id
                )
            issue["evidence"].append(sources[f.path].cite(ev["start_line"]))
            issue["rationale"] += (
                " A base importer names this declaration. Resolution is "
                + edge["resolution"]
                + "."
            )
            break


def related(path: str, candidate: str) -> bool:
    name = PurePosixPath(path).stem
    return test_path(candidate) and PurePosixPath(candidate).stem in {
        f"test_{name}",
        f"{name}_test",
        f"{name}.test",
        f"{name}.spec",
    }


def compare(
    db: DB, repo: Repo, base: Pinned, cfg: Settings, body: Comparison
) -> Record:
    if (body.head is None) == (body.patch is None):
        raise HTTPException(422)
    head = snapshot(db, repo, body.head) if body.head else None
    old_run = graph.projection(db, base)
    new_run = graph.projection(db, head) if head else None
    old = files(db, base)
    new = files(db, head) if head else old
    before, after = artifacts(old), artifacts(new)
    patch = {}
    if body.patch is not None:
        patch = apply_patch(cfg, body.patch, set(old), lambda p: read(db, old[p]))
        for path, text in patch.items():
            if text is None:
                del after[path]
            else:
                raw = text.encode()
                after[path] = Artifact("", sha(raw), len(raw))
    edits = [e for e in changes(before, after) if e.kind != "unchanged"]
    total = sum(
        side[path].size
        for e in edits
        for side, path in ((before, e.old_path or e.path), (after, e.path))
        if path in side
    )
    if len(edits) > MAX_FILES or total > MAX_BYTES:
        raise HTTPException(413)
    changed_tests = {e.path for e in edits if test_path(e.path) and e.path in after}
    result: Record = dict(
        base=base.id,
        head=head.id if head else None,
        base_run=old_run.id,
        head_run=new_run.id if new_run else None,
        changes=[],
        findings=[],
        ai="no candidate" if body.ai else "off",
    )
    limits = Limits(**{f.name: getattr(cfg, f.name) for f in fields(Limits)})
    with ParserProcess(limits) as parser:
        for e in edits:
            path = e.old_path or e.path
            a, b = Document(path, "", Extraction()), Document(e.path, "", Extraction())
            graphs = []
            if path in old:
                a, root = document(db, old_run, old[path])
                graphs.append(affected(cfg, db, base, old_run, root))
            if e.path in after:
                if head and new_run:
                    b, root = document(db, new_run, new[e.path])
                    graphs.append(affected(cfg, db, head, new_run, root))
                else:
                    proposed = patch[e.path]
                    assert proposed is not None
                    b = Document(
                        e.path, proposed, parser.run(detect(e.path), proposed.encode())
                    )
            incomplete = any(
                doc.unit.status != "parsed"
                or doc.unit.diagnostics
                or len({s["qualified"] for s in doc.unit.symbols})
                != len(doc.unit.symbols)
                for doc in (a, b)
            )
            if max(a.text.count("\n"), b.text.count("\n")) > 2000:
                raise HTTPException(413)
            delta = [] if incomplete else symbols(a, b)
            issues = inspect_change(a, b, delta)
            if path in old and issues:
                attach_imports(db, old, graphs[0], issues, delta)
            tests = {
                item["path"] for g in graphs for item in g["items"] if item["test"]
            }
            guesses = sorted(p for p in after if p not in tests and related(e.path, p))[
                :10
            ]
            if (
                issues
                and not test_path(e.path)
                and not changed_tests.intersection(tests.union(guesses))
            ):
                issues.append(finding("missing_tests", issues[0]["evidence"]))
            result["changes"].append(
                dict(
                    path=e.path,
                    old_path=e.old_path,
                    kind=e.kind,
                    symbols=delta,
                    incomplete=incomplete,
                    graphs=graphs,
                    suggested=guesses,
                )
            )
            result["findings"].extend(issues)
            if len(graph.encoder.dump_json(result)) > cfg.response_bytes:
                raise HTTPException(413)
    return result


@router.post("/review")
def review(
    request: Request, db: DB, repo: Repo, record: Pinned, body: Comparison
) -> Record:
    if not slot.acquire(blocking=False):
        raise HTTPException(429)
    try:
        cfg = config(request)
        result = compare(db, repo, record, cfg, body)
        if body.ai and result["findings"]:
            candidate = min(
                result["findings"],
                key=lambda r: {"high": 0, "medium": 1, "low": 2}[r["severity"]],
            )
            # Release session and repository locks during inference. Reauthorize
            # before returning any evidence, even if the generator abstained.
            repo_id = repo.id
            db.commit()
            result["ai"] = explain(candidate, cfg.ai_timeout)
            scope(repo_id, request, db, current(request, db))
            if len(graph.encoder.dump_json(result)) > cfg.response_bytes:
                candidate.pop("hypothesis", None)
                result["ai"] = "withheld"
        return result
    except (Failure, UnicodeError) as exc:
        raise HTTPException(422) from exc
    finally:
        slot.release()
