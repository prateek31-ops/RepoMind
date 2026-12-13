"""Phase 4 local API benchmark. Times and corpus labels are kept separate from the parser."""

import argparse
import json
import os
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from ingestion import BASE, ROOT, Client, sample


def ground_truth(count: int) -> set[tuple[str, str]]:
    # In each language family, every module consumes the next, wrapping at the end.
    files = [f"view{i}." + ("js", "ts", "jsx", "tsx")[i % 4] for i in range(count)]
    rates = [f"rate{i}.py" for i in range(count)]
    return {
        (group[i], group[(i + 1) % count])
        for group in (files, rates)
        for i in range(count)
    }


def pages(client: Client, url: str) -> list[dict[str, Any]]:
    rows = []
    offset = 0
    while True:
        page = client.call(url + "&limit=100&offset=" + str(offset))
        rows.extend(page["items"])
        if page["next_offset"] is None:
            return rows
        offset = page["next_offset"]


def size(repo: str) -> int:
    rid = UUID(repo.split("/")[-1])
    query = " UNION ALL ".join(
        f"SELECT sum(pg_column_size(t)) AS bytes FROM {table} t WHERE repo_id='{rid}'"
        for table in (
            "syntax_units",
            "symbols",
            "syntax_chunks",
            "analyses",
            "graph_nodes",
            "dependency_edges",
        )
    )
    return int(
        subprocess.check_output(
            [
                "python",
                "infra/compose.py",
                "exec",
                "-T",
                "db",
                "psql",
                "-U",
                "postgres",
                "-d",
                "repomind",
                "-Atc",
                "SELECT sum(bytes) FROM (" + query + ") r",
            ],
            cwd=ROOT,
            timeout=30,
        )
    )


def measure(
    client: Client, repo: str, branch: str, count: int, prior: int = 0
) -> dict[str, Any]:
    source = client.run(repo, branch)
    snap = client.call(repo + "/snapshots")["items"][0]
    assert snap["commit_oid"] == source["commit_oid"]
    path = repo + "/snapshots/" + snap["id"] + "/analysis"
    before = time.monotonic()
    job = client.call(path, {})
    while not job["finished_at"] and time.monotonic() - before < 240:
        time.sleep(0.25)
        job = client.call(repo + "/index-jobs/" + job["id"])
    if job["state"] != "completed":
        raise RuntimeError(job["state"], job["error"])
    wall = (time.monotonic() - before) * 1000
    attempt = job["attempts"][-1]
    worker = (
        datetime.fromisoformat(attempt["ended_at"])
        - datetime.fromisoformat(attempt["started_at"])
    ).total_seconds() * 1000
    stages = attempt["timings_ms"]
    analysis = client.call(path)["analysis"]
    stats = analysis["stats"]
    nodes = {n["id"]: n["path"] for n in pages(client, path + "/nodes?files=true")}
    edges = pages(client, path + "/imports?resolution=exact")
    observed = {(nodes[e["source"]], nodes[e["target"]]) for e in edges}
    expected = ground_truth(count)
    assert observed == expected and len(edges) == len(expected) == stats["files"]
    root = next(k for k, v in nodes.items() if v == "rate0.py")
    samples = []
    for _ in range(5):
        start = time.monotonic()
        graph = client.call(path + "/graph?depth=5&node=" + root)
        samples.append(round((time.monotonic() - start) * 1000, 2))
        assert len(graph["nodes"]) == 6 and not graph["truncated"]
    return dict(
        commit=source["commit_oid"],
        fingerprint=analysis["fingerprint"],
        stats=stats,
        worker_ms=round(worker, 2),
        end_to_end_ms=round(wall, 2),
        stages_ms={k: round(v, 2) for k, v in stages.items()},
        parsed_per_extraction_second=round(
            stats["parsed"] * 1000 / stages["extraction"], 2
        ),
        expected=len(expected),
        correct=len(observed & expected),
        predicted=len(edges),
        graph_ms=samples,
        artifact_row_bytes=size(repo) - prior,
        worker_cgroup_bytes_after=sample(),
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--trials", type=int, default=2)
    args = parser.parse_args()
    if (
        os.getenv("COMPOSE_PROJECT_NAME") != "repomind-p4"
        or BASE != "http://127.0.0.1:15174"
    ):
        raise SystemExit("Use isolated repomind-p4 on 15174")
    results = []
    for count in (20, 200):
        for trial in range(args.trials):
            dataset = f"atlas{count}"
            client = Client()
            repo = client.create(dataset)
            base = measure(client, repo, "base", count)
            inc = measure(client, repo, "main", count, base["artifact_row_bytes"])
            fresh = Client()
            full = measure(fresh, fresh.create(dataset), "main", count)
            assert (
                full["commit"] == inc["commit"]
                and full["fingerprint"] == inc["fingerprint"]
            )
            assert (
                full["stats"]["parsed"] == count * 2
                and inc["stats"]["parsed"] == count // 5
            )
            peak = int(
                subprocess.check_output(
                    [
                        "python",
                        "infra/compose.py",
                        "exec",
                        "-T",
                        "worker",
                        "cat",
                        "/sys/fs/cgroup/memory.peak",
                    ],
                    cwd=ROOT,
                    timeout=30,
                )
            )
            results.append(
                dict(
                    dataset=dataset,
                    trial=trial + 1,
                    base=base,
                    incremental=inc,
                    full=full,
                    worker_lifetime_peak_bytes=peak,
                )
            )
            print(dataset, trial + 1, full["worker_ms"], inc["worker_ms"], flush=True)
            args.output.write_text(
                json.dumps(results, indent=2) + "\n", encoding="utf-8", newline="\n"
            )


if __name__ == "__main__":
    main()
