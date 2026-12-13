"""Frozen line-anchor metrics. Duplicate or overlapping hits cannot earn another gain."""

import math
import statistics
from typing import Any

type Row = dict[str, Any]


def percentile(values: list[float], p: float) -> float:
    return sorted(values)[max(0, math.ceil(p * len(values)) - 1)]


def score(labels: list[list[Any]] | None, hits: list[Row]) -> Row:
    if labels is None:
        return {"judged": False}
    gold = {(p, n): g for p, n, g in labels}
    if not gold:
        return dict(judged=True, answerable=False, no_result=int(not hits))
    used: set[tuple[str, int]] = set()
    spans: set[tuple[str, int, int]] = set()
    gains = []
    files = {p for p, _ in gold}
    paths: list[str] = []
    for h in hits[:10]:
        path = h["path"]
        a, b = h["start_line"], h["end_line"]
        if path not in paths:
            paths.append(path)
        relevant = [
            k for k in gold if k[0] == path and a <= k[1] <= b and k not in used
        ]
        span = (path, a, b)
        if not relevant or span in spans:
            gains.append(0)
        else:
            gains.append(max(gold[k] for k in relevant))
            used.update(relevant)
        spans.add(span)

    def dcg(values: list[int]) -> float:
        return float(sum((2**v - 1) / math.log2(i + 2) for i, v in enumerate(values)))

    result: Row = dict(
        judged=True,
        answerable=True,
        mrr=next((1 / i for i, v in enumerate(gains, 1) if v), 0.0),
    )
    for k in (1, 5, 10):
        count = sum(v > 0 for v in gains[:k])
        result.update(
            {
                f"recall{k}": count / len(gold),
                f"precision{k}": count / k,
                f"hit{k}": int(count > 0),
                f"ndcg{k}": dcg(gains[:k])
                / dcg(sorted(gold.values(), reverse=True)[:k]),
                f"file_recall{k}": len(set(paths[:k]) & files) / len(files),
            }
        )
    return result


def aggregate(rows: list[Row]) -> Row:
    answers = [r["metrics"] for r in rows if r["metrics"].get("answerable")]
    absent = [r for r in rows if "no_result" in r["metrics"]]
    times = [r["wall_ms"] for r in rows]
    evidence = [h["valid"] for row in rows for h in row["hits"]]
    summary: Row = (
        {
            k: round(statistics.mean(m[k] for m in answers), 6)
            for k in answers[0]
            if k not in ("judged", "answerable")
        }
        if answers
        else {}
    )
    return dict(
        summary,
        answerable=len(answers),
        unanswerable=len(absent),
        no_result=sum(r["metrics"]["no_result"] for r in absent),
        p50=percentile(times, 0.5),
        p95=percentile(times, 0.95),
        citations=len(evidence),
        valid=sum(evidence),
    )
