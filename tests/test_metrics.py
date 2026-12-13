"""Hand-calculated retrieval examples and reproducibility of the saved scores."""

import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evals" / "runners"))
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
