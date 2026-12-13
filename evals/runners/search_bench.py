"""Measure complete local jobs and the exact filtered pgvector query plan."""

import argparse
import json
import subprocess
from pathlib import Path
from typing import Any
from uuid import UUID

from ingestion import ROOT
from search_client import Workspace, guard


def docker(*args: str) -> str:
    return subprocess.check_output(
        ["docker", "exec", *args], cwd=ROOT, timeout=25, text=True
    )


def size_and_plan(w: Workspace) -> dict[str, Any]:
    rid = UUID(w.repo.split("/")[-1])
    idx = UUID(w.index)
    snap = UUID(w.snapshot)
    query = f"""
    SELECT json_build_object(
    'vector_bytes',sum(pg_column_size(v.value)),
    'vector_digest',md5(string_agg(v.value::text,'|' order by d.position)),
    'posting_bytes',(SELECT sum(pg_column_size(p)) FROM search_postings p WHERE repo_id='{rid}' AND index_id='{idx}'),
    'document_bytes',sum(pg_column_size(d)))
    FROM search_documents d JOIN embeddings v ON v.repo_id=d.repo_id AND v.fingerprint=d.embedding
    WHERE d.repo_id='{rid}' AND d.index_id='{idx}';
    SELECT set_config('rm.actor',(select created_by::text from repositories where id='{rid}'),false);
    SELECT set_config('rm.repo','{rid}',false);
    SET ROLE repomind_app;
    EXPLAIN (ANALYZE,FORMAT JSON) SELECT d.position, v.value <=> ('[1,'||repeat('0,',382)||'0]')::vector(384) AS distance
    FROM search_documents d JOIN LATERAL
       (SELECT value FROM embeddings WHERE repo_id='{rid}' AND fingerprint=d.embedding
         AND profile=(SELECT profile FROM search_indexes WHERE id='{idx}') LIMIT 1) v ON true
    WHERE d.repo_id='{rid}' AND d.index_id='{idx}' AND d.snapshot_id='{snap}'
    ORDER BY distance,d.position LIMIT 50;"""
    lines = docker(
        "repomind-p5-db-1",
        "psql",
        "-qAtX",
        "-v",
        "ON_ERROR_STOP=1",
        "-U",
        "postgres",
        "-d",
        "repomind",
        "-c",
        query,
    ).splitlines()
    result: dict[str, Any] = json.loads(lines[0])
    plan = json.loads("".join(lines[3:]))[0]

    def summarize(node: dict[str, Any]) -> dict[str, Any]:
        return dict(
            operation=node["Node Type"],
            rows=node["Actual Rows"],
            index=node.get("Index Name"),
            children=[summarize(n) for n in node.get("Plans", [])],
        )

    result.update(plan=summarize(plan["Plan"]), execution_ms=plan["Execution Time"])
    return result


def memory() -> dict[str, Any]:
    return {
        name: dict(
            zip(
                ("current", "lifetime_peak"),
                map(
                    int,
                    docker(
                        f"repomind-p5-{name}-1",
                        "cat",
                        "/sys/fs/cgroup/memory.current",
                        "/sys/fs/cgroup/memory.peak",
                    ).split(),
                ),
                strict=True,
            )
        )
        for name in ("worker", "inference", "db")
    }


def measure(w: Workspace, branch: str) -> dict[str, Any]:
    w.prepare(branch)
    index = w.build()
    timings = []
    for mode in ("vector", "keyword", "hybrid", "dependency_hybrid"):
        for query in (
            "price7",
            "format6",
            "Plan1",
            "calculate a quote",
            "present a value on screen",
            "rate2",
            "render3",
            "convert amount to string",
        ):
            data = w.search(query, mode)
            timings.append(
                dict(
                    query=query,
                    mode=mode,
                    wall_ms=data["wall_ms"],
                    **data["timings_ms"],
                )
            )
    result = dict(
        **index, storage=size_and_plan(w), queries=timings, memory_bytes=memory()
    )
    result["inputs_per_s"] = round(
        1000 * index["stats"]["generated"] / index["stages_ms"]["embedding"], 3
    )
    return result


def main() -> None:
    guard()
    parser = argparse.ArgumentParser()
    parser.add_argument("--branch", choices=("main", "edited"), default="main")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--trials", type=int, default=2, choices=range(1, 5))
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    report: list[dict[str, Any]] = (
        json.loads(args.output.read_bytes()) if args.resume else []
    )
    if any(row.get("branch", "main") != args.branch for row in report):
        raise ValueError("Cannot mix workloads")
    for size in (20, 200):
        for trial in range(args.trials):
            dataset = f"atlas{size}" + ("edit" if args.branch == "edited" else "")
            if any(t["dataset"] == dataset and t["trial"] == trial + 1 for t in report):
                continue
            w = Workspace(dataset)
            model = w.client.call(w.repo + "/search-model")
            base = measure(w, "base")
            incremental = measure(w, args.branch)
            full = measure(Workspace(dataset), args.branch)
            assert (
                incremental["commit"] == full["commit"]
                and incremental["fingerprint"] == full["fingerprint"]
            )
            assert (
                incremental["storage"]["vector_digest"]
                == full["storage"]["vector_digest"]
            )
            assert (
                incremental["stats"]["inference_calls"]
                < full["stats"]["inference_calls"]
            )
            report.append(
                dict(
                    dataset=dataset,
                    branch=args.branch,
                    trial=trial + 1,
                    model=model,
                    base=base,
                    incremental=incremental,
                    full=full,
                )
            )
            args.output.write_text(
                json.dumps(report, indent=2) + "\n", encoding="utf8", newline="\n"
            )
            print(
                dataset,
                trial + 1,
                full["worker_ms"],
                incremental["worker_ms"],
                flush=True,
            )


if __name__ == "__main__":
    main()
