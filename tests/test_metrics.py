"""Hand-calculated retrieval examples and reproducibility of the saved scores."""

import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evals" / "runners"))
from evaluate import reference, verify_replay  # noqa: E402
from metrics import aggregate, score  # noqa: E402


class RetrievalMetrics(unittest.TestCase):
    def test_graded_and_overlapping(self) -> None:
        labels = [["a", 2, 2], ["b", 1, 1]]
        hits = [
            dict(path=p, start_line=a, end_line=b)
            for p, a, b in [
                ("a", 3, 5),
                ("a", 1, 3),
                ("a", 1, 3),
                ("a", 2, 6),
                ("b", 1, 2),
            ]
        ]
        result = score(labels, hits)
        self.assertEqual(result["recall1"], 0)
        self.assertEqual(result["file_recall1"], 0.5)
        self.assertEqual(result["recall5"], 1)
        self.assertEqual(result["precision5"], 0.4)
        self.assertEqual(result["precision10"], 0.2)
        self.assertEqual(result["mrr"], 0.5)
        self.assertAlmostEqual(
            result["ndcg10"],
            (3 / math.log2(3) + 1 / math.log2(6)) / (3 + 1 / math.log2(3)),
        )

    def test_unjudged_absent_and_miss(self) -> None:
        self.assertEqual(score(None, []), {"judged": False})
        self.assertEqual(score([], [])["no_result"], 1)
        self.assertEqual(score([], [{}])["no_result"], 0)
        self.assertEqual(score([["a", 1, 1]], [])["hit10"], 0)

    def test_reference(self) -> None:
        held = json.loads((ROOT / "evals/held.json").read_bytes())
        dev = json.loads((ROOT / "evals/dev.json").read_bytes())
        report = json.loads(
            (ROOT / "backend/src/repomind/evaluation.json").read_bytes()
        )
        self.assertEqual(reference(ROOT / "evals/phase5", held), report)
        labels = {q["id"]: q["labels"] for q in held["queries"]}
        self.assertEqual(len(labels), len(held["queries"]))
        self.assertFalse(set(labels).intersection(q["id"] for q in dev["queries"]))
        rows = []
        for source in held["sources"]:
            data = json.loads((ROOT / f"evals/phase5/{source}.json").read_bytes())
            self.assertEqual(data["index"]["commit"], held["sources"][source][2])
            for row in data["rows"]:
                self.assertEqual(score(labels[row["id"]], row["hits"]), row["metrics"])
                rows.append(row)
        for mode, summary in report["summary"].items():
            selected = [r for r in rows if r["mode"] == mode]
            self.assertCountEqual([r["id"] for r in selected], list(labels))
            self.assertEqual(aggregate(selected), summary)
            self.assertEqual(summary["valid"], summary["citations"])

    def test_replay_checks_rank_order_independently_of_timing(self) -> None:
        original = ROOT / "evals/phase5/billing.json"
        data = json.loads(original.read_bytes())
        row = next(r for r in data["rows"] if len(r["hits"]) > 1)
        with tempfile.TemporaryDirectory() as folder:
            replay = Path(folder) / "billing.json"
            row["wall_ms"] += 1
            replay.write_text(json.dumps(data), encoding="utf8")
            verify_replay(original, replay)
            row["hits"].reverse()
            replay.write_text(json.dumps(data), encoding="utf8")
            with self.assertRaisesRegex(ValueError, "ranking"):
                verify_replay(original, replay)

    def test_replay_preserves_legacy_graph_evidence(self) -> None:
        data = json.loads((ROOT / "evals/phase5/billing.json").read_bytes())
        edge = next(h["graph"] for r in data["rows"] for h in r["hits"] if h["graph"])
        with tempfile.TemporaryDirectory() as folder:
            original = Path(folder) / "legacy.json"
            edge.pop("seed_path", None)
            edge.pop("seed_line", None)
            original.write_text(json.dumps(data), encoding="utf8")
            replay = Path(folder) / "billing.json"
            edge.update(seed_path="ui/index.ts", seed_line=1)
            replay.write_text(json.dumps(data), encoding="utf8")
            verify_replay(original, replay)
            edge["seed"] += 1
            replay.write_text(json.dumps(data), encoding="utf8")
            with self.assertRaisesRegex(ValueError, "citation"):
                verify_replay(original, replay)

    def test_saved_benchmark_pairs(self) -> None:
        for workload in ("benchmark", "edits"):
            path = ROOT / f"evals/phase5-{workload}.json"
            trials = json.loads(path.read_bytes())
            self.assertEqual(len(trials), 4)
            self.assertEqual(len({(t["dataset"], t["trial"]) for t in trials}), 4)
            for trial in trials:
                full, update = trial["full"], trial["incremental"]
                self.assertEqual(trial["model"]["provider"], "local")
                for key in ("commit", "profile", "fingerprint"):
                    self.assertEqual(full[key], update[key])
                self.assertEqual(
                    full["storage"]["vector_digest"],
                    update["storage"]["vector_digest"],
                )
                stats = update["stats"]
                self.assertEqual(
                    stats["documents"], stats["generated"] + stats["reused"]
                )
                self.assertEqual(stats["inference_calls"], stats["generated"])
                self.assertLess(
                    stats["inference_calls"], full["stats"]["inference_calls"]
                )
                self.assertEqual(stats["generated"] == 0, workload == "benchmark")
                for run in (full, update):
                    self.assertEqual(len(run["queries"]), 32)
                    self.assertTrue(all(q["wall_ms"] > 0 for q in run["queries"]))
