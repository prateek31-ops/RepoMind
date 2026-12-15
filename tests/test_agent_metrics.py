"""Recompute all scores from the published answers and synthetic evidence."""

import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVALS = ROOT / "evals"
sys.path.insert(0, str(EVALS / "runners"))
from agent_eval import STRATEGIES, Row, grade, summary  # noqa: E402


class AgentMetrics(unittest.TestCase):
    def test_investigation_requires_valid_citation(self) -> None:
        case = dict(anchors=[["a", 3]], criteria=["timeout"], category="investigate")
        answer = dict(summary="timeout", evidence="E1", fix="change", test="verify")
        run = dict(
            evidence=[dict(id="E1", path="a", start_line=2, end_line=4)],
            result=dict(context=["E1"], answer=answer),
        )
        self.assertTrue(grade(case, run, True)["investigation"])
        self.assertFalse(grade(case, run, False)["investigation"])

    def test_coordinates_and_support(self) -> None:
        case = {
            "anchors": [["a", 3], ["b", 5]],
            "criteria": ["refund", "paid"],
            "category": "direct",
        }
        result = {
            "context": ["E1"],
            "answer": {"summary": "refund paid", "evidence": "E1"},
        }
        run = {
            "evidence": [{"id": "E1", "path": "a", "start_line": 2, "end_line": 3}],
            "result": result,
        }
        self.assertTrue(grade(case, run, True)["correct"])
        self.assertEqual(grade(case, run, True)["coverage"], 0.5)
        self.assertFalse(grade(case, run, False)["correct"])
        result["answer"] = {"summary": "refund", "evidence": "E1"}
        self.assertFalse(grade(case, run, True)["correct"])
        result["answer"] = {"summary": "refund paid", "evidence": "E2"}
        self.assertFalse(grade(case, run, True)["anchor_support"])

    def test_abstention_denominators(self) -> None:
        rows = []
        for positive, stop in [
            (True, True),
            (False, True),
            (False, False),
            (False, True),
        ]:
            case = {
                "anchors": [["a", 2]] if positive else [],
                "category": "direct",
                "criteria": [],
            }
            run = {"result": {"status": "abstained" if stop else "retrieved"}}
            rows.append(
                {
                    "grade": grade(case, run, None),
                    "state": "completed",
                    "events": [],
                    "strategy": "agent",
                    "elapsed_ms": 1,
                }
            )
        metrics = summary(rows)
        self.assertEqual(metrics["abstention_precision"], 0.6667)
        self.assertEqual(metrics["abstention_recall"], 0.6667)
        self.assertIsNone(metrics["timings"]["run_ms"]["p95"])

    def test_held_results(self) -> None:
        cases = (EVALS / "agent-held.json").read_bytes()
        data = json.loads(cases)
        held = {c["id"]: c for c in data["cases"]}
        dev = json.loads((EVALS / "agent-dev.json").read_bytes())
        self.assertTrue(set(held).isdisjoint(c["id"] for c in dev["cases"]))
        self.assertTrue(
            {c["question"] for c in data["cases"]}.isdisjoint(
                c["question"] for c in dev["cases"]
            )
        )
        report = json.loads((EVALS / "phase6-held.json").read_bytes())
        public = json.loads(
            (ROOT / "backend/src/repomind/agent_evaluation.json").read_bytes()
        )
        self.assertEqual(public, {k: v for k, v in report.items() if k != "rows"})
        self.check_rows(report, STRATEGIES)

    def test_agent_replay(self) -> None:
        report = json.loads((EVALS / "phase6-agent-replay.json").read_bytes())
        self.check_rows(report, ("agent",))
        self.assertTrue(all(r["policy"] == "evidence-v2" for r in report["rows"]))

    def check_rows(self, report: Row, strategies: tuple[str, ...]) -> None:
        cases = (EVALS / "agent-held.json").read_bytes()
        data = json.loads(cases)
        held = {c["id"]: c for c in data["cases"]}
        source = json.loads((EVALS / "agentlab.json").read_bytes())
        self.assertEqual(report["cases_sha256"], hashlib.sha256(cases).hexdigest())
        self.assertEqual(report["commit"], data["commit"])
        self.assertEqual(report["security"], {"request": 422, "scope": 404})
        self.assertEqual(set(report["summary"]), set(strategies))
        for strategy in strategies:
            rows = [row for row in report["rows"] if row["strategy"] == strategy]
            self.assertCountEqual(
                [row["id"] for row in rows], set(held) - report["security"].keys()
            )
            for row in rows:
                refs = {r["id"]: r for r in row["evidence"]}
                for lead in row.get("branches", []):
                    ref = refs[lead["evidence"]]
                    self.assertLessEqual(ref["start_line"], lead["guard_line"])
                    self.assertEqual(lead["guard_line"] + 1, lead["exception_line"])
                    self.assertLessEqual(lead["exception_line"], ref["end_line"])
                    self.assertTrue(set(lead["related"]) <= refs.keys())
                    line = source[ref["path"]].splitlines()[lead["exception_line"] - 1]
                    error = held[row["id"]]["error"]
                    self.assertEqual(
                        lead["error_match"],
                        error.casefold() in line.casefold() if error else None,
                    )
                for ref in row["evidence"]:
                    raw = "\n".join(
                        source[ref["path"]].split("\n")[
                            ref["start_line"] - 1 : ref["end_line"]
                        ]
                    )
                    self.assertEqual(
                        hashlib.sha256(raw.encode()).hexdigest(), ref["digest"]
                    )
                run = {
                    "result": {
                        **row,
                        "context": [ref["id"] for ref in row["evidence"]],
                    },
                    "evidence": row["evidence"],
                }
                self.assertEqual(
                    grade(held[row["id"]], run, row["grade"]["coordinate"]),
                    row["grade"],
                )
            self.assertEqual(summary(rows), report["summary"][strategy])
