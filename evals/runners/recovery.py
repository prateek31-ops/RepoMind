"""Destructive fault injection limited to a dedicated disposable QA stack."""

import argparse
import json
import subprocess
import time
import urllib.error
from pathlib import Path
from typing import Any

from search_client import Workspace, guard


def main() -> None:
    guard()
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--interrupt-isolated-worker", action="store_true", required=True
    )
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    worker = subprocess.check_output(
        [
            "docker",
            "inspect",
            "-f",
            '{{index .Config.Labels "com.docker.compose.project"}}',
            "repomind-p5-worker-1",
        ],
        text=True,
        timeout=10,
    ).strip()
    if worker != "repomind-p5":
        raise SystemExit("Expected isolated worker")
    w = Workspace("atlas200")
    w.prepare("main")
    call = w.client.call
    endpoint = w.path + "/search-index"

    def build(kind: str) -> dict[str, Any]:
        return call(endpoint, dict(analysis_id=w.analysis, kind=kind))

    def compose(*args: str) -> None:
        subprocess.run(
            ["python", "infra/compose.py", "--profile", "semantic", *args],
            check=True,
            timeout=90,
        )

    w.index = w.wait(build("lexical"))["id"]
    assert w.search("price7", "keyword")["items"]
    job = build("enriched")

    def poll(job: dict[str, Any], embedding: bool = False) -> dict[str, Any]:
        t = time.monotonic()
        while not job["finished_at"] and time.monotonic() - t < 90:
            time.sleep(0.15)
            job = call(w.repo + "/index-jobs/" + job["id"])
            if embedding and job["state"] == "embedding":
                break
        return job

    job = poll(job, True)
    assert job["state"] == "embedding", job["state"]
    t = time.monotonic()
    try:
        subprocess.run(
            ["docker", "kill", "repomind-p5-worker-1"], check=True, timeout=20
        )
        assert (
            call(endpoint)["index"]["id"] == w.index
            and w.search("price7", "keyword")["items"]
        )
    finally:
        compose("start", "worker")
    done = w.wait(job)
    outcomes = [a["outcome"] for a in done["attempts"]]
    result: dict[str, Any] = dict(
        dataset="atlas200",
        outcomes=outcomes,
        recovery_seconds=round(time.monotonic() - t, 2),
    )
    print(result, flush=True)
    assert outcomes == ["lease_expired", "completed"]
    w.index = job["id"]
    try:
        compose("stop", "inference")
        body: dict[str, Any] = dict(
            snapshot_id=w.snapshot, index_id=w.index, query="price7", mode="vector"
        )
        try:
            call(w.repo + "/search", body)
        except urllib.error.HTTPError as e:
            result["offline_status"] = e.code
        assert result.get("offline_status") == 409
        body["fallback"] = True
        fallback = call(w.repo + "/search", body)
        result["fallback"] = fallback["mode"]
        assert fallback["items"] and fallback["mode"] == "keyword"
        failed = poll(build("source"))
        print(failed["state"], failed["error"], flush=True)
        result.update(
            failed=failed["error"], stats=failed["attempts"][-1].get("embedding_stats")
        )
        assert failed["state"] == "failed" and call(endpoint)["index"]["id"] == w.index
    finally:
        compose("up", "-d", "--no-deps", "--wait", "inference")
    result["load_ms"] = call(w.repo + "/search-model")["load_ms"]
    result["queries"] = []
    for query in [
        "price7",
        "quote for a customer",
        "rate2",
        "calculate value",
        "Plan1",
        "render3",
    ]:
        r = w.search(query, "vector")
        result["queries"].append(
            dict(query=query, wall_ms=r["wall_ms"], **r["timings_ms"])
        )
    args.output.write_text(json.dumps(result, indent=2) + "\n", newline="\n")
    print(result)


if __name__ == "__main__":
    main()
