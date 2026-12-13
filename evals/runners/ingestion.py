"""Drive the real authenticated API and worker. Synthetic fixtures only unless --github."""

import argparse
import http.cookiejar
import json
import os
import secrets
import subprocess
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

BASE = "http://127.0.0.1:" + os.environ.get("RM_WEB_PORT", "15173")
ROOT = Path(__file__).resolve().parents[2]


class Client:
    def __init__(self) -> None:
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
        )
        self.csrf = ""
        data = {
            "email": f"{uuid4()}@example.org",
            "password": secrets.token_urlsafe(32),
        }
        self.call("/users", data)
        self.csrf = self.call("/sessions", data)["csrf_token"]

    def call(self, path: str, data: dict[str, str] | None = None) -> dict[str, Any]:
        req = urllib.request.Request(
            BASE + "/api/v1" + path,
            json.dumps(data).encode() if data is not None else None,
            {
                "Content-Type": "application/json",
                "Origin": BASE,
                "X-RepoMind": "1",
                "X-CSRF-Token": self.csrf,
                "Idempotency-Key": str(uuid4()),
            },
        )
        with self.opener.open(req, timeout=12) as response:
            result: dict[str, Any] = json.load(response)
            return result

    def create(self, locator: str) -> str:
        source = "github" if locator.startswith("https:") else "local"
        return "/repositories/" + str(
            self.call(
                "/repositories", {"source_kind": source, "source_locator": locator}
            )["id"]
        )

    def run(self, repo: str, branch: str) -> dict[str, Any]:
        before = time.monotonic()
        endpoint = repo + "/index-jobs"
        job = self.call(endpoint, {"branch": branch} if branch else {})
        while not job["finished_at"] and time.monotonic() - before < 420:
            time.sleep(0.25)
            job = self.call(endpoint + "/" + job["id"])
        if job["state"] != "completed":
            raise RuntimeError(job["state"], job["error"], job["attempt"])
        attempt = job["attempts"][-1]
        stats = self.call(repo + "/snapshots/" + job["snapshot_id"])
        worker_ms = (
            datetime.fromisoformat(attempt["ended_at"])
            - datetime.fromisoformat(attempt["started_at"])
        ).total_seconds() * 1000
        return {
            "worker_ms": round(worker_ms, 2),
            "end_to_end_ms": round((time.monotonic() - before) * 1000, 2),
            "stages_ms": {k: round(v, 2) for k, v in attempt["timings_ms"].items()},
            "entries": stats["included"] + stats["excluded"],
            **{
                k: stats[k]
                for k in (
                    "included",
                    "excluded",
                    "processed",
                    "reused",
                    "processed_bytes",
                    "total_bytes",
                    "manifest",
                    "commit_oid",
                    "changes",
                )
            },
        }


def sample() -> int:
    return int(
        subprocess.check_output(
            [
                "python",
                "infra/compose.py",
                "exec",
                "-T",
                "worker",
                "cat",
                "/sys/fs/cgroup/memory.current",
            ],
            cwd=ROOT,
            timeout=20,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--github", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--trials", type=int, default=2)
    args = parser.parse_args()
    if (
        os.environ.get("COMPOSE_PROJECT_NAME") != "repomind-p3"
        or BASE != "http://127.0.0.1:15173"
    ):
        raise SystemExit("Use the isolated Phase 3 project on 15173")
    if args.github:
        account = Client()
        print(account.run(account.create("https://github.com/octocat/Hello-World"), ""))
        return
    results = []
    for dataset in ("small", "medium"):
        for trial in range(args.trials):
            first = Client()
            second = Client()
            repo = first.create(dataset)
            baseline = first.run(repo, "base")
            incremental = first.run(repo, "main")
            full = second.run(second.create(dataset), "main")
            assert incremental["manifest"] == full["manifest"]
            assert incremental["processed"] == incremental["included"] // 20
            assert full["processed"] == full["included"]
            results.append(
                {
                    "dataset": dataset,
                    "trial": trial + 1,
                    "base": baseline,
                    "incremental": incremental,
                    "full": full,
                    "worker_cgroup_bytes_after": sample(),
                }
            )
            print(
                dataset,
                trial + 1,
                full["worker_ms"],
                incremental["worker_ms"],
                flush=True,
            )
    report = json.dumps(results, indent=2) + "\n"
    if args.output:
        args.output.write_text(report, encoding="utf-8")
    else:
        print(report)


if __name__ == "__main__":
    main()
