"""Drive the local API and Celery in the isolated evaluation project."""

import os
import time
from datetime import datetime
from typing import Any

from ingestion import BASE, Client


def guard() -> None:
    if (
        BASE != "http://127.0.0.1:15175"
        or os.getenv("COMPOSE_PROJECT_NAME") != "repomind-p5"
    ):
        raise SystemExit("Select the isolated Phase 5 project")


class Workspace:
    def __init__(self, source: str) -> None:
        guard()
        self.client = Client()
        self.repo = self.client.create(source)

    def wait(self, job: dict[str, Any]) -> dict[str, Any]:
        deadline = time.monotonic() + 240
        while not job["finished_at"] and time.monotonic() < deadline:
            time.sleep(0.25)
            job = self.client.call(self.repo + "/index-jobs/" + job["id"])
        if job["state"] != "completed":
            raise RuntimeError(job["state"], job["error"], job["attempt"])
        return job

    def prepare(self, branch: str) -> None:
        self.source = self.client.run(self.repo, branch)
        self.snapshot = self.client.call(self.repo + "/snapshots")["items"][0]["id"]
        self.path = self.repo + "/snapshots/" + self.snapshot
        self.analysis = self.wait(self.client.call(self.path + "/analysis", {}))["id"]

    def build(self, kind: str = "enriched") -> dict[str, Any]:
        endpoint = self.path + "/search-index"
        before = time.monotonic()
        job = self.wait(
            self.client.call(endpoint, dict(analysis_id=self.analysis, kind=kind))
        )
        wall = (time.monotonic() - before) * 1000
        result = self.client.call(endpoint)["index"]
        self.index = result["id"]
        attempt = job["attempts"][-1]
        assert (
            result["stats"]["semantic"]
            and result["configuration"]["provider"] == "local"
        )
        return dict(
            commit=self.source["commit_oid"],
            profile=result["profile"],
            fingerprint=result["fingerprint"],
            stats=result["stats"],
            stages_ms={k: round(v, 3) for k, v in attempt["timings_ms"].items()},
            wall_ms=round(wall, 2),
            worker_ms=round(
                (
                    datetime.fromisoformat(attempt["ended_at"])
                    - datetime.fromisoformat(attempt["started_at"])
                ).total_seconds()
                * 1000,
                2,
            ),
        )

    def search(self, query: str, mode: str) -> dict[str, Any]:
        start = time.monotonic()
        result = self.client.call(
            self.repo + "/search",
            dict(
                snapshot_id=self.snapshot, index_id=self.index, query=query, mode=mode
            ),
        )
        assert result["mode"] == mode and result["index_id"] == self.index
        result["wall_ms"] = round((time.monotonic() - start) * 1000, 3)
        return result
