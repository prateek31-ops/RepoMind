"""Replay receipts for the two synthetic QA repositories, without inference."""

import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVALS = ROOT / "evals"
sys.path.insert(0, str(EVALS / "runners"))
sys.path.insert(0, str(ROOT / "infra"))
from agent_eval import grade, summary  # noqa: E402
from changes import summarize  # noqa: E402
from fixtures import project  # noqa: E402
from quality import evidence_metrics  # noqa: E402


class Quality(unittest.TestCase):
    def test_change_receipt(self) -> None:
        raw = (EVALS / "changes-v1.json").read_bytes()
        report = json.loads((EVALS / "phase7-changes.json").read_bytes())
        self.assertEqual(hashlib.sha256(raw).hexdigest(), report["sha256"])
        rows = report["rows"]
        self.assertEqual(summarize(rows), report["summary"])
        cases = [c for d in json.loads(raw)["sets"] for c in d["cases"]]
        self.assertEqual(len(cases), 14)
        for case, row in zip(cases, rows, strict=True):
            self.assertEqual(row["id"], case["id"])
            self.assertEqual(row["harmless"], case["harmless"])
            self.assertEqual(row["impact"]["expected"], case["impact"])
            self.assertEqual(row["findings"]["expected"], case["expected"])
            self.assertGreater(row["ms"], 0)
            self.assertTrue(all(c["valid"] for c in row["citations"]))
            if row["id"] == "broken syntax":
                self.assertTrue(row["incomplete"])
                self.assertFalse(row["findings"]["actual"])

    def test_frozen_quality_receipts(self) -> None:
        raw = (EVALS / "quality-v1.json").read_bytes()
        data = json.loads(raw)
        sources = {
            "project": {k: v.decode() for k, v in project().items()},
            "portal": json.loads((EVALS / "portal.json").read_bytes()),
        }
        cases = {
            c["id"]: (c, sources[d["source"]]) for d in data["sets"] for c in d["cases"]
        }
        self.assertEqual(len(cases), 32)
        for arm in ("before", "single", "agent"):
            report = json.loads((EVALS / f"quality-{arm}.json").read_bytes())
            self.assertEqual(hashlib.sha256(raw).hexdigest(), report["sha256"])
            rows = report["rows"]
            self.assertCountEqual([r["id"] for r in rows], cases.keys())
            for r in rows:
                c, src = cases[r["id"]]
                ids = {}
                for ref in r["evidence"]:
                    lines = src[ref["path"]].split("\n")
                    body = "\n".join(lines[ref["start_line"] - 1 : ref["end_line"]])
                    self.assertEqual(
                        hashlib.sha256(body.encode()).hexdigest(), ref["digest"]
                    )
                    ids[ref["id"]] = body
                answer = r["answer"] or {}
                for obs in answer.get("observations", []):
                    self.assertIn(obs["text"], ids[obs["evidence"]])
                    self.assertIn(obs["evidence"], answer["citations"])
                if answer and arm != "before":
                    self.assertEqual(set(answer["citations"]), set(r["coordinates"]))
                run = dict(
                    evidence=r["evidence"],
                    result=dict(answer=answer, status=r["status"], context=list(ids)),
                )
                self.assertEqual(grade(c, run, r["grade"]["coordinate"]), r["grade"])
            self.assertEqual(summary(rows), report["summary"])
            metrics = evidence_metrics(data, rows)
            self.assertEqual(metrics["resolved"], metrics["total"])
