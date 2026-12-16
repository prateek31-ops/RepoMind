"""Static change rules. Every location is constructed from the actual side's lines."""

import re
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import cached_property
from uuid import UUID

from repomind.generation import LocalGenerator, safe, validate
from repomind.patches import lines
from repomind.sources import Failure
from repomind.syntax import Extraction, Record, detect


@dataclass
class Document:
    path: str
    text: str
    unit: Extraction
    snapshot: UUID | None = None
    file: UUID | None = None

    @cached_property
    def rows(self) -> list[str]:
        return lines(self.text)

    def cite(self, line: int) -> Record:
        rows = self.rows
        if not 1 <= line <= len(rows):
            raise Failure("bad_location")
        return dict(
            path=self.path,
            line=line,
            snapshot=self.snapshot,
            file=self.file,
            quote=rows[line - 1].rstrip("\r\n")[:300],
        )


def declarations(doc: Document) -> dict[str, Record]:
    names = Counter(s["qualified"] for s in doc.unit.symbols)
    return {
        s["qualified"]: s
        for s in doc.unit.symbols
        if s["qualified"] and names[s["qualified"]] == 1
    }


def normalized(doc: Document, symbol: Record) -> bytes:
    body = doc.text.encode()[symbol["start_byte"] : symbol["end_byte"]]
    return body.replace(symbol["name"].encode(), b"<name>", 1)


def symbols(before: Document, after: Document) -> list[Record]:
    old, new = declarations(before), declarations(after)
    removed = old.keys() - new.keys()
    added = set(new) - set(old)

    def key(doc: Document, s: Record) -> tuple[str, str, bytes]:
        return s["kind"], s["qualified"].rpartition(".")[0], normalized(doc, s)

    prior = Counter(key(before, old[n]) for n in removed)
    targets = {n: key(after, new[n]) for n in added}
    result = []
    for name, s in old.items():
        target = name
        if name in removed:
            k = key(before, s)
            options = [n for n, v in targets.items() if v == k]
            if prior[k] == 1 and len(options) == 1:
                target = options[0]
                added.remove(target)
        t = new.get(target)
        if not t:
            kind = "deleted"
        elif name != target:
            kind = "renamed"
        elif s["fingerprint"] != t["fingerprint"] or s["exported"] != t["exported"]:
            kind = "modified"
        elif before.path != after.path:
            kind = "moved"
        else:
            continue
        result.append(
            dict(
                name=name,
                kind=kind,
                to=target if name != target else None,
                before=before.cite(s["start_line"]),
                after=after.cite(t["start_line"]) if t else None,
            )
        )
    for name in sorted(added):
        result.append(
            dict(
                name=name,
                kind="added",
                to=None,
                before=None,
                after=after.cite(new[name]["start_line"]),
            )
        )
    return result


RULES = {
    "interface": (
        "high",
        "A declaration disappeared, moved, lost its export or changed its callable signature. Existing imports or calls may break.",
        "Check importers and argument bindings. Update callers or keep a compatible entry point.",
        "Compared unique syntax declarations. Runtime compatibility depends on callers.",
    ),
    "validation": (
        "medium",
        "A branch condition changed or was removed. Different inputs may now reach this path.",
        "Compare accepted inputs on both sides of the boundary and preserve required checks.",
        "Changed condition text. Intent and reachability are unknown.",
    ),
    "exception": (
        "medium",
        "An explicit exception path changed. Callers may handle a different failure.",
        "Verify caught exception types and test the failure path.",
        "Changed raise or throw statement. Handling elsewhere is unknown.",
    ),
    "dependency": (
        "medium",
        "An import was removed or changed. Consumers may lose a binding.",
        "Check remaining references and the replacement module.",
        "Import syntax changed. A replacement may be equivalent.",
    ),
    "dynamic_execution": (
        "high",
        "New dynamic code evaluation could process untrusted input.",
        "Use an explicit parser or allowlisted operations and verify input provenance.",
        "Direct call in the syntax tree. Input trust and shadowing are unknown.",
    ),
    "missing_tests": (
        "low",
        "No corresponding test edit was identified for this risk.",
        "Add or update a focused regression test for the changed behavior.",
        "Based on import paths and test filenames. Existing coverage may suffice.",
    ),
}


def finding(category: str, refs: list[Record]) -> Record:
    severity, explanation, action, rationale = RULES[category]
    return dict(
        category=category,
        severity=severity,
        explanation=explanation,
        action=action,
        rationale=rationale,
        evidence=refs,
        origin="static",
    )


def inspect_change(a: Document, b: Document, edits: list[Record]) -> list[Record]:
    if detect(a.path) == detect(b.path) == "text":
        return []
    results = []
    old, new = declarations(a), declarations(b)
    for edit in edits:
        if not edit["before"]:
            continue
        name = edit["name"]
        s = old[name]
        if not s["exported"] and s["kind"] != "method":
            continue
        if edit["kind"] == "modified" and s["exported"] == new[name]["exported"]:
            if s["kind"] not in {"function", "method", "constructor"}:
                continue
            signatures = [re.sub(r"\s+", "", r["signature"]) for r in (s, new[name])]
            if signatures[0] == signatures[1]:
                continue
        results.append(
            finding("interface", [r for r in (edit["before"], edit["after"]) if r])
        )
    left, right = a.rows, b.rows
    if max(len(left), len(right)) > 2000:
        raise Failure("line_limit")

    def clean(line: str) -> str:
        return line.strip().rstrip(";")

    def classify(line: str) -> str:
        if re.match(r"^(?:if|elif|assert)\b", line):
            return "validation"
        if re.match(r"^(?:raise|throw)\b", line):
            return "exception"
        if re.match(r"^(?:from|import)\s", line):
            return "dependency"
        return ""

    calls = {
        ref["start_line"]
        for ref in b.unit.refs
        if ref["kind"] == "call" and ref["name"] in {"eval", "exec"}
    }
    matcher = SequenceMatcher(None, list(map(clean, left)), list(map(clean, right)))
    for tag, i, j, k, end in matcher.get_opcodes():
        if tag == "equal":
            continue
        fresh: dict[str, list[int]] = {}
        for m in range(k, end):
            text = clean(right[m])
            category = classify(text)
            if category:
                fresh.setdefault(category, []).append(m)
            if m + 1 in calls:
                results.append(finding("dynamic_execution", [b.cite(m + 1)]))
        for n in range(i, j):
            category = classify(clean(left[n]))
            if not category:
                continue
            refs = [a.cite(n + 1)]
            if fresh.get(category):
                refs.append(b.cite(fresh[category].pop(0) + 1))
            results.append(finding(category, refs))
        for m in fresh.get("exception", []):
            results.append(finding("exception", [b.cite(m + 1)]))
    unique = {
        (f["category"], f["evidence"][0]["snapshot"], f["evidence"][0]["line"]): f
        for f in results
    }
    return list(unique.values())


def explain(item: Record, timeout: int) -> str:
    """Optional local interpretation of one prevalidated finding. No new targets."""
    evidence = {f"E{i}": r["quote"] for i, r in enumerate(item["evidence"], 1)}
    if not all(safe(v) for v in evidence.values()):
        return "withheld"
    question = (
        item["explanation"]
        + " Which expression should a reviewer check and why? Quote it exactly."
    )
    try:
        draft = LocalGenerator().generate(
            question, evidence, False, min(timeout, 12), lambda: None
        )
        answer = validate(draft.text, evidence, False)
        key = answer["evidence"]
        quote = evidence[key].strip()
        if len(quote) >= 5 and quote in answer["summary"]:
            item["hypothesis"] = dict(text=answer["summary"], evidence=int(key[1:]) - 1)
            return "hypothesis"
    except Failure:
        pass
    return "withheld"
