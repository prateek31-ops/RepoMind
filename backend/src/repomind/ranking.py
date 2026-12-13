"""Snapshot-scoped lexical statistics and deterministic rank fusion."""

import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from pathlib import PurePosixPath

LEXICAL = "code-v1"
WORD = re.compile(r"\w+(?:[./]\w+)*")
BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def tokens(value: str) -> list[str]:
    result: list[str] = []
    for match in WORD.finditer(value):
        whole = match[0]
        variants = [whole]
        parts = re.split(r"[./]", whole)
        if len(parts) > 1:
            variants.extend(parts)
        for name in parts:
            pieces = BOUNDARY.sub(" ", name.replace("_", " ")).split()
            if pieces != [name]:
                variants.extend(pieces)
        result.extend(v.casefold() for v in variants if v and len(v.casefold()) <= 128)
    return result


def terms(source: str, path: str, symbol: str | None, doc: str | None) -> Counter[str]:
    return Counter(
        tokens(source) + tokens(path) + tokens(symbol or "") * 3 + tokens(doc or "")
    )


def test_path(path: str) -> bool:
    p = PurePosixPath(path.casefold())
    return bool(
        {"test", "tests", "__tests__"}.intersection(p.parts)
        or p.name.startswith("test_")
        or p.stem.endswith(("_test", ".test", ".spec"))
    )


def bm25(
    tf: int, df: int, length: int, n: int, avg: float, k1: float = 1.2, b: float = 0.75
) -> float:
    if not tf or not df or not n or not avg:
        return 0.0
    return (
        math.log1p((n - df + 0.5) / (df + 0.5))
        * tf
        * (k1 + 1)
        / (tf + k1 * (1 - b + b * length / avg))
    )


def order(scores: Mapping[int, float], cap: int) -> list[int]:
    return sorted(scores, key=lambda i: (-scores[i], i))[:cap]


def fusion(lists: Iterable[tuple[list[int], float]], constant: int) -> dict[int, float]:
    scores: dict[int, float] = defaultdict(float)
    for ids, weight in lists:
        for rank, i in enumerate(dict.fromkeys(ids), 1):
            scores[i] += weight / (constant + rank)
    return dict(scores)
