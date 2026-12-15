"""Frozen Phase 6.5 comparison. Use only the isolated fixture stack."""

import argparse
import hashlib
import json
import os

from agent_eval import Row, covers, evaluate, prepare, summary
from ingestion import BASE, ROOT, Client


def evidence_metrics(cases: Row, rows: list[Row]) -> Row:
    labels = {q["id"]: q for d in cases["sets"] for q in d["cases"]}
    required = found = cited = resolved = aligned = total = prose = gained = 0
    for row in rows:
        case = labels[row["id"]]
        refs = {r["id"]: r for r in row["evidence"]}
        answer = row["answer"] or {}
        ids = answer.get("citations", [answer["evidence"]] if answer else [])
        assert len(ids) == len(set(ids)) and set(ids) <= refs.keys()
        initial = next(
            (
                e["context_ids"]
                for e in row["events"]
                if e["name"] == "search_code" and "context_ids" in e
            ),
            None,
        )
        for anchor in case["anchors"]:
            hits = {key for key, r in refs.items() if covers(anchor, r)}
            required += 1
            found += bool(hits)
            cited += bool(hits.intersection(ids))
            if initial is not None and hits and not hits.intersection(initial):
                gained += 1
        for key in ids:
            total += 1
            aligned += any(covers(a, refs[key]) for a in case["anchors"])
            resolved += (
                row.get("coordinates", {}).get(key, row["grade"]["coordinate"]) is True
            )
        if answer and answer.get("origin", "model").startswith("model"):
            prose += 1
    return dict(
        required=required,
        found=found,
        cited=cited,
        aligned=aligned,
        resolved=resolved,
        total=total,
        model_prose=prose,
        added_after_search=gained
        if all(r["policy"] == "evidence-v3" for r in rows)
        else None,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("arm", choices=["before", "single", "agent"])
    arm = parser.parse_args().arm
    if (
        BASE != "http://127.0.0.1:15176"
        or os.environ.get("COMPOSE_PROJECT_NAME") != "repomind-p6"
    ):
        raise SystemExit("Select isolated QA")
    cases = (ROOT / "evals/quality-v1.json").read_bytes()
    path = ROOT / f"evals/quality-{arm}.json"
    rows: list[Row] = []
    with path.open("x", encoding="utf8", newline="\n") as out:
        report: Row = dict(sha256=hashlib.sha256(cases).hexdigest(), rows=rows)
        for dataset in json.loads(cases)["sets"]:
            client = Client()
            root, conv = prepare(client, dataset)
            report["model"] = client.call(root + "/model")
            for case in dataset["cases"]:
                row = evaluate(
                    client, root, conv, case, "single" if arm == "single" else "agent"
                )
                assert row["policy"] == (
                    "evidence-v2" if arm == "before" else "evidence-v3"
                )
                rows.append(row)
                print(arm, row["id"], row["state"], flush=True)
                out.seek(0)
                json.dump(report, out, indent=1)
                out.flush()
        report["summary"] = summary(rows)
        out.seek(0)
        json.dump(report, out, indent=1)
        out.write("\n")


if __name__ == "__main__":
    main()
