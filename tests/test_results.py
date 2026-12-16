"""Keep the public aggregate dashboard traceable to local receipts."""

import json
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "web/src/results.json"


def load(name: str) -> Any:
    return json.loads((ROOT / (name + ".json")).read_bytes())


def results() -> dict[str, Any]:
    search = load("backend/src/repomind/evaluation")
    costs = []
    for name, dataset in [("phase3", "medium"), ("phase5-edits", "atlas200edit")]:
        trials = [r for r in load("evals/" + name) if r["dataset"] == dataset]
        costs.append(
            {k: [r[k]["worker_ms"] for r in trials] for k in ("full", "incremental")}
        )
    agents = []
    for arm in ("before", "agent"):
        d = load("evals/quality-" + arm)["summary"]
        agents.append(
            dict(
                tools=d["tools"],
                answers=d["answers"],
                total=d["n"],
                latency=d["timings"]["run_ms"],
            )
        )
    return dict(
        search=search["summary"],
        questions=len(search["queries"]),
        costs=costs,
        agents=agents,
        changes=load("evals/phase8-changes")["summary"],
    )


class SavedResults(unittest.TestCase):
    def test_dashboard(self) -> None:
        self.assertEqual(json.loads(TARGET.read_bytes()), results())


if __name__ == "__main__":
    TARGET.write_bytes((json.dumps(results(), indent=2) + "\n").encode())
