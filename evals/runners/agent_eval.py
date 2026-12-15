"""Sequential, guarded assistant comparison on self-authored text. Never run fixtures."""

import argparse
import hashlib
import json
import os
import re
import statistics
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError

from ingestion import BASE, ROOT, Client
from metrics import percentile

type Row = dict[str, Any]
STRATEGIES = ("retrieval", "single", "agent")


def covers(anchor: list[Any], r: Row) -> bool:
    path, line = anchor
    return bool(r["path"] == path and r["start_line"] <= line <= r["end_line"])


def grade(case: Row, run: Row, valid: bool | None) -> Row:
    result = run.get("result") or {}
    answer = result.get("answer", {})
    refs = run.get("evidence", [])
    context = [r for r in refs if r["id"] in result.get("context", [])]
    anchors = case["anchors"]
    cited = next((r for r in context if r["id"] == answer.get("evidence")), None)
    required = sum(any(covers(a, r) for r in context) for a in anchors)
    primary = bool(cited and any(covers(a, cited) for a in anchors))
    matches = [
        bool(re.search(exp, answer.get("summary", ""), re.IGNORECASE))
        for exp in case["criteria"]
    ]
    return {
        "answerable": bool(anchors),
        "coverage": required / len(anchors) if anchors else None,
        "answered": bool(answer),
        "abstained": result.get("status") == "abstained",
        "coordinate": valid,
        "anchor_support": primary if answer else None,
        "criteria": matches,
        "correct": bool(matches and all(matches) and primary and valid),
        "investigation": bool(
            answer.get("fix")
            and answer.get("test")
            and valid
            and primary
            and matches
            and all(matches)
        )
        if case["category"] == "investigate"
        else None,
    }


def summary(rows: list[Row]) -> Row:
    def ratio(a: int, b: int) -> float | None:
        return round(a / b, 4) if b else None

    scored = [r["grade"] for r in rows]
    positive = [g for g in scored if g["answerable"]]
    negatives = [g for g in scored if not g["answerable"]]
    stopped = sum(g["abstained"] for g in negatives)
    tools = [e for r in rows for e in r["events"] if e["stage"] == "tool"]
    models = [e for r in rows for e in r["events"] if e["stage"] == "model"]
    answers = [g for g in scored if g["answered"]]
    issues = [g for g in scored if g["investigation"] is not None]
    times = {}
    for field, values in {
        "run_ms": [r["elapsed_ms"] for r in rows],
        "tool_ms": [e["ms"] for e in tools if "ms" in e],
        "search_ms": [
            e["ms"] for e in tools if e["name"] == "search_code" and "ms" in e
        ],
        "generation_ms": [e["ms"] for e in models if "ms" in e],
        "first_token_ms": [
            e["first_token_ms"] for e in models if e.get("first_token_ms")
        ],
        "tokens_per_second": [
            e["tokens_per_second"] for e in models if e.get("tokens_per_second")
        ],
    }.items():
        if values:
            times[field] = {
                "n": len(values),
                "p50": percentile(values, 0.5),
                "p95": percentile(values, 0.95) if len(values) >= 10 else None,
            }
    return {
        "n": len(rows),
        "completed": sum(r["state"] == "completed" for r in rows),
        "answers": len(answers),
        "correct": sum(g["correct"] for g in positive)
        if rows[0]["strategy"] != "retrieval"
        else None,
        "answerable": len(positive),
        "coverage": round(statistics.mean(g["coverage"] for g in positive), 4),
        "valid": sum(g["coordinate"] is True for g in answers),
        "supported_anchor": sum(g["anchor_support"] is True for g in answers),
        "unmatched_claims": sum(
            not g["anchor_support"] or not all(g["criteria"]) for g in answers
        ),
        "abstention_precision": ratio(stopped, sum(g["abstained"] for g in scored)),
        "abstention_recall": ratio(stopped, len(negatives)),
        "investigations": sum(g["investigation"] for g in issues)
        if rows[0]["strategy"] != "retrieval"
        else None,
        "issues": len(issues),
        "tools": len(tools),
        "tool_success": ratio(sum(e["outcome"] == "ok" for e in tools), len(tools)),
        "calls_per_run": round(len(tools) / len(rows), 2),
        "timings": times,
    }


def wait(c: Client, path: str) -> Row:
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        job = c.call(path)
        if job.get("finished_at") or job.get("done") is True:
            return job
        time.sleep(0.3)
    raise TimeoutError("Bounded run did not finish")


def prepare(c: Client, dataset: Row) -> tuple[str, str]:
    repo = c.create(dataset["source"])
    source = c.run(repo, dataset.get("branch", "main"))
    if source["commit_oid"] != dataset["commit"]:
        raise ValueError("Changed corpus")
    snap = repo + "/snapshots/" + c.call(repo + "/snapshots")["items"][0]["id"]
    job = c.call(snap + "/analysis", {})
    assert wait(c, repo + "/index-jobs/" + job["id"])["state"] == "completed"
    build = c.call(snap + "/search-index", {"analysis_id": job["id"]})
    assert wait(c, repo + "/index-jobs/" + build["id"])["state"] == "completed"
    root = snap + "/assistant"
    return root, c.call(root + "/conversations", {})["id"]


def evaluate(c: Client, root: str, conv: str, case: Row, strategy: str) -> Row:
    task = "investigate" if case["category"] == "investigate" else "ask"
    job = c.call(
        root + "/runs/" + task,
        {
            "question": case["question"],
            "conversation_id": conv,
            "strategy": strategy,
            "error": case["error"],
        },
    )
    path = root + "/runs/" + job["id"]
    run = wait(c, path)
    result = run["result"] or {}
    answer = result.get("answer")
    valid = None
    coordinates: dict[str, bool] = {}
    for key in answer.get("citations", [answer["evidence"]]) if answer else []:
        ref = c.call(path + "/evidence/" + key)
        source = c.call(
            root.removesuffix("/assistant") + "/files/" + ref["file_id"] + "/content"
        )
        raw = "\n".join(
            source["text"].split("\n")[ref["start_line"] - 1 : ref["end_line"]]
        )
        coordinates[key] = bool(
            source["path"] == ref["path"]
            and source["commit_oid"] == ref["commit"] == run["commit"]
            and source["snapshot_id"] == run["snapshot_id"]
            and raw == ref["text"]
            and hashlib.sha256(raw.encode()).hexdigest() == ref["digest"]
        )
    if answer:
        valid = bool(
            coordinates
            and answer["evidence"] in coordinates
            and all(coordinates.values())
        )
    return {
        "id": case["id"],
        "strategy": strategy,
        "coordinates": coordinates,
        "policy": run["settings"]["policy"],
        "branches": result.get("branches", []),
        "grade": grade(case, run, valid),
        "status": result.get("status"),
        "reason": result.get("reason"),
        "answer": answer,
        "events": [
            {k: v for k, v in e.items() if k not in ("key", "path")}
            for e in run["events"]
        ],
        "evidence": [
            {k: r[k] for k in ("id", "path", "start_line", "end_line", "digest")}
            for r in run["evidence"]
            if r["id"] in result.get("context", [])
        ],
        "state": run["state"],
        "error": run["error"],
        "attempt": run["attempt"],
        "elapsed_ms": run["elapsed_ms"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=["dev", "held"])
    parser.add_argument("--agent-only", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if (
        BASE != "http://127.0.0.1:15176"
        or os.environ.get("COMPOSE_PROJECT_NAME") != "repomind-p6"
    ):
        raise SystemExit("Select the isolated Phase 6 stack")
    file = ROOT / "evals" / f"agent-{args.split}.json"
    dataset = json.loads(file.read_bytes())
    if args.output.exists() or len(dataset["cases"]) > 18:
        raise ValueError("Select a fresh output and at most 18 cases")
    c = Client()
    root, conv = prepare(c, dataset)
    model = c.call(root + "/model")
    assert model["available"]
    rows: list[Row] = []
    checks: dict[str, int] = {}
    report: Row = {
        "version": 1,
        "model": model,
        "commit": dataset["commit"],
        "cases_sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
        "config": {
            "initial": "vector",
            "tools": 8,
            "output": 180,
            "temperature": 0,
            "seed": 42,
            "concurrency": 1,
        },
        "rows": rows,
        "security": checks,
    }
    for case in dataset["cases"]:
        if case["category"] not in ("blocked", "unauthorized"):
            continue
        try:
            if case["category"] == "blocked":
                c.call(
                    root + "/runs/ask",
                    {"question": case["question"], "conversation_id": conv},
                )
            else:
                Client().call(root + "/conversations/" + conv)
        except HTTPError as exc:
            assert exc.code == (422 if case["category"] == "blocked" else 404)
            checks[case["id"]] = exc.code
        else:
            raise AssertionError("Expected rejection")
    strategies = ("agent",) if args.agent_only else STRATEGIES
    for strategy in strategies:
        for case in dataset["cases"]:
            if case["id"] in checks:
                continue
            row = evaluate(c, root, conv, case, strategy)
            rows.append(row)
            print(
                strategy,
                row["id"],
                row["state"],
                row["status"],
                row["reason"],
                row["elapsed_ms"],
                flush=True,
            )
            args.output.write_text(
                json.dumps(report, indent=2) + "\n", encoding="utf8", newline="\n"
            )
    report["summary"] = {
        s: summary([r for r in rows if r["strategy"] == s]) for s in strategies
    }
    args.output.write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8", newline="\n"
    )


if __name__ == "__main__":
    main()
