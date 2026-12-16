"""Replay the frozen read-only changes against disposable QA accounts."""

import argparse
import hashlib
import json
import os
import time
from difflib import unified_diff
from pathlib import Path
from typing import Any

from agent_eval import wait
from ingestion import BASE, ROOT, Client
from metrics import percentile

Row = dict[str, Any]


def summarize(rows: list[Row]) -> Row:
    result: Row = {}
    for name in ("impact", "findings"):
        hits = expected = actual = 0
        for row in rows:
            labels = set(row[name]["expected"])
            predictions = set(row[name]["actual"])
            expected += len(labels)
            actual += len(predictions)
            hits += len(labels & predictions)
        result[name] = dict(
            hits=hits,
            expected=expected,
            actual=actual,
            precision=round(hits / actual, 4) if actual else None,
            recall=round(hits / expected, 4) if expected else None,
        )
    harmless = [r for r in rows if r["harmless"]]
    ms = [r["ms"] for r in rows]
    result.update(
        harmless=len(harmless),
        false_positives=sum(len(r["findings"]["actual"]) for r in harmless),
        citations=sum(len(r["citations"]) for r in rows),
        valid=sum(c["valid"] for r in rows for c in r["citations"]),
        p50_ms=percentile(ms, 0.5),
        p95_ms=percentile(ms, 0.95),
    )
    return result


def evaluate(d: Row) -> list[Row]:
    c = Client()
    repo = c.create(d["source"])
    assert c.run(repo, d["branch"])["commit_oid"] == d["commit"]
    sid = c.call(repo + "/snapshots")["items"][0]["id"]
    root = repo + "/snapshots/" + sid
    job = c.call(root + "/analysis", {})
    assert wait(c, repo + "/index-jobs/" + job["id"])["state"] == "completed"
    files = {f["path"]: f["id"] for f in c.call(root + "/files?limit=50")["items"]}

    def source(p: str) -> str:
        response = c.call(root + "/files/" + files[p] + "/content")
        assert (
            response["commit_oid"] == d["commit"]
            and response["path"] == p
            and response["next_byte"] is None
        )
        return str(response["text"])

    rows = []
    for case in d["cases"]:
        path = case["path"]
        old = source(path)
        assert old.count(case["old"]) == 1
        new = old.replace(case["old"], case["new"])
        patch = "".join(
            unified_diff(
                old.splitlines(True),
                new.splitlines(True),
                "a/" + path,
                "b/" + path if new else "/dev/null",
            )
        )
        start = time.monotonic()
        data = c.call(root + "/analysis/review", {"patch": patch})
        ms = round((time.monotonic() - start) * 1000, 2)
        (change,) = data["changes"]
        assert path == change["path"] and data["base"] == sid
        targets = sorted(i["path"] for i in change["graphs"][0]["items"])
        checks = []
        categories = []
        for finding in data["findings"]:
            assert finding["evidence"][0]["path"] == path
            categories.append(finding["category"])
            for ref in finding["evidence"]:
                p = ref["path"]
                if ref["snapshot"] is None:
                    valid = p == path and ref["file"] is None
                    text = new
                else:
                    valid = ref["snapshot"] == sid and ref["file"] == files[p]
                    text = source(p)
                index = ref["line"] - 1
                lines = text.splitlines()
                valid = (
                    valid
                    and 0 <= index < len(lines)
                    and lines[index][:300] == ref["quote"]
                )
                checks.append(
                    dict(
                        path=p,
                        line=index + 1,
                        proposed=ref["snapshot"] is None,
                        valid=valid,
                    )
                )
        rows.append(
            dict(
                id=case["id"],
                ms=ms,
                harmless=case["harmless"],
                incomplete=change["incomplete"],
                impact=dict(expected=case["impact"], actual=targets),
                findings=dict(expected=case["expected"], actual=sorted(categories)),
                citations=checks,
            )
        )
    return rows


if __name__ == "__main__":
    if (
        BASE != "http://127.0.0.1:15176"
        or os.environ.get("COMPOSE_PROJECT_NAME") != "repomind-p6"
    ):
        raise SystemExit("Select isolated QA")
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    output = parser.parse_args().output
    if output.exists():
        raise SystemExit("Choose a fresh output file")
    raw = (ROOT / "evals/changes-v1.json").read_bytes()
    rows = [r for d in json.loads(raw)["sets"] for r in evaluate(d)]
    report = dict(
        sha256=hashlib.sha256(raw).hexdigest(), rows=rows, summary=summarize(rows)
    )
    with output.open("x", newline="\n") as f:
        print(json.dumps(report, indent=1), file=f)
    print(report["summary"])
