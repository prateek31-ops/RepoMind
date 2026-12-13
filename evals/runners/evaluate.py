"""Evaluate real local inference against versioned, preassigned labels."""

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from ingestion import ROOT
from metrics import aggregate, score
from search_client import Workspace, guard

MODES = ("keyword", "vector", "hybrid", "dependency_hybrid")
type Row = dict[str, Any]


def verify(w: Workspace, cache: dict[str, bytes], h: Row) -> bool:
    key = h["file_id"]
    if key not in cache:
        page = w.client.call(w.path + "/files/" + key + "/content")
        assert page["next_byte"] is None and page["path"] == h["path"]
        cache[key] = page["text"].encode()
    raw = cache[key]
    a, b = h["start_byte"], h["end_byte"]
    return bool(
        h["snapshot_id"] == w.snapshot
        and h["commit_oid"] == w.source["commit_oid"]
        and h["repo_id"] == w.repo.split("/")[-1]
        and raw[a:b] == h["excerpt"].encode()
        and hashlib.sha256(raw[a:b]).hexdigest() == h["digest"]
        and h["start_line"] == 1 + raw[:a].count(b"\n")
        and h["end_line"] == 1 + raw[:b].removesuffix(b"\n").count(b"\n")
    )


def evaluate(w: Workspace, queries: list[Row], modes: tuple[str, ...]) -> list[Row]:
    rows = []
    cache: dict[str, bytes] = {}
    for q in queries:
        for mode in modes:
            result = w.search(q["query"], mode)
            assert (
                result["rrf"] == 60
                and result["candidates"] == 50
                and not result["context_limited"]
            )
            hits = []
            for h in result["items"]:
                valid = verify(w, cache, h)
                assert valid
                hits.append(
                    dict(
                        valid=valid,
                        **{
                            k: h[k]
                            for k in (
                                "position",
                                "path",
                                "start_line",
                                "end_line",
                                "score",
                                "keyword_rank",
                                "vector_rank",
                                "graph",
                            )
                        },
                    )
                )
            rows.append(
                dict(
                    id=q["id"],
                    source=q["source"],
                    category=q["category"],
                    mode=mode,
                    hits=hits,
                    metrics=score(q["labels"], hits),
                    wall_ms=result["wall_ms"],
                    timings_ms=result["timings_ms"],
                )
            )
    return rows


def summarize(rows: list[Row]) -> Row:
    return {
        mode: aggregate([r for r in rows if r["mode"] == mode])
        for mode in MODES
        if any(r["mode"] == mode for r in rows)
    }


def run(name: str, dev: Row, held: Row, folder: Path, max_queries: int) -> None:
    source, branch, commit = held["sources"][name]
    questions = [q for q in held["queries"] if q["source"] == name]
    practice = [q for q in dev["queries"] if q["source"] == name]
    if len(questions) + len(practice) > max_queries:
        raise ValueError("Evaluation query budget exceeded")
    w = Workspace(source)
    w.prepare(branch)
    if w.source["commit_oid"] != commit:
        raise ValueError(
            "Source moved. Freeze a new version and review labels before evaluating."
        )
    print(
        name,
        w.source["included"],
        w.source["exclusions"] if "exclusions" in w.source else w.source["excluded"],
        flush=True,
    )
    files = {f["path"] for f in w.client.call(w.path + "/files?limit=100")["items"]}
    missing = {
        label[0]
        for q in questions + practice
        for label in q["labels"]
        if label[0] not in files
    }
    if missing:
        print("Unavailable judgment paths", sorted(missing), flush=True)
    ablation = {}
    if practice:
        w.build("source")
        ablation["source"] = evaluate(w, practice, ("vector",))
    index = w.build()
    if practice:
        ablation["enriched"] = evaluate(w, practice, ("vector",))
    rows = evaluate(w, questions, MODES)
    (folder / (name + ".json")).write_text(
        json.dumps(
            dict(
                index=index, ablation=ablation, rows=rows, unavailable=sorted(missing)
            ),
            separators=(",", ":"),
        )
        + "\n",
        encoding="utf8",
        newline="\n",
    )
    print(name, len(rows), "searches", flush=True)


def report(folder: Path, held: Row) -> None:
    bench = json.loads((ROOT / "evals" / "phase5-benchmark.json").read_bytes())
    edits = ROOT / "evals" / "phase5-edits.json"
    if edits.is_file():
        bench.extend(json.loads(edits.read_bytes()))
    data = {
        name: json.loads((folder / (name + ".json")).read_bytes())
        for name in held["sources"]
    }
    rows = [row for values in data.values() for row in values["rows"]]
    labels = {q["id"]: q for q in held["queries"]}
    assert len(rows) == len(labels) * 4
    for row in rows:
        assert score(labels[row["id"]]["labels"], row["hits"]) == row["metrics"]
    detail = [
        dict(
            q,
            results={
                r["mode"]: dict(
                    metrics=r["metrics"],
                    ms=r["wall_ms"],
                    top=[
                        [h["path"], h["start_line"], h["end_line"]]
                        for h in r["hits"][:3]
                    ],
                )
                for r in rows
                if r["id"] == q["id"]
            },
        )
        for q in held["queries"]
    ]
    output = dict(
        version=held["version"],
        digest=hashlib.sha256(json.dumps(held, sort_keys=True).encode()).hexdigest(),
        config=held["config"],
        queries=detail,
        sources=held["sources"],
        summary=summarize(rows),
        categories={
            c: summarize([r for r in rows if r["category"] == c])
            for c in sorted({r["category"] for r in rows})
        },
        repositories={k: summarize(v["rows"]) for k, v in data.items()},
        dev={
            k: aggregate(
                [row for v in data.values() for row in v["ablation"].get(k, [])]
            )
            for k in ("source", "enriched")
        },
        indexing=[
            dict(
                dataset=t["dataset"],
                trial=t["trial"],
                throughput=t["full"]["inputs_per_s"],
                generated=t["incremental"]["stats"]["generated"],
                reused=t["incremental"]["stats"]["reused"],
            )
            for t in bench
        ],
    )
    (ROOT / "backend/src/repomind/evaluation.json").write_text(
        json.dumps(output, separators=(",", ":")) + "\n", encoding="utf8", newline="\n"
    )
    print(output["summary"])


def main() -> None:
    guard()
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "targets", nargs="+", choices=["portal", "billing", "pallets", "report"]
    )
    parser.add_argument("--max-queries", type=int, choices=range(1, 81), default=64)
    args = parser.parse_args()
    held, dev = (
        json.loads((ROOT / "evals" / (k + ".json")).read_bytes())
        for k in ("held", "dev")
    )
    folder = ROOT / "evals" / "phase5"
    folder.mkdir(exist_ok=True)
    for name in args.targets:
        if name == "report":
            report(folder, held)
        else:
            run(name, dev, held, folder, args.max_queries)


if __name__ == "__main__":
    main()
