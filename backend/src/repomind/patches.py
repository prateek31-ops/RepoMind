"""Apply a small, exact unified patch in memory. No filesystem access or fuzzy offsets."""

import re
from collections.abc import Callable

from repomind.config import Settings
from repomind.manifest import content_rule, path_rule
from repomind.sources import Budget, Entry, Failure

MAX_FILES = 12
MAX_BYTES = 256 * 1024
HUNK = re.compile(r"@@ -(\d{1,7})(?:,(\d{1,7}))? \+(\d{1,7})(?:,(\d{1,7}))? @@(?: .*)?")
NO_EOL = r"\ No newline at end of file"


def require(ok: object) -> None:
    if not ok:
        raise Failure("invalid_patch")


def lines(text: str) -> list[str]:
    parts = text.split("\n")
    return [p + "\n" for p in parts[:-1]] + ([parts[-1]] if parts[-1] else [])


def apply_patch(
    cfg: Settings, patch: str, existing: set[str], read: Callable[[str], str]
) -> dict[str, str | None]:
    raw = patch.encode()
    require(len(raw) <= 49152 and not content_rule(raw))
    patch = patch.replace("\r\n", "\n").removesuffix("\n")
    rows = patch.split("\n")
    require("\r" not in patch and len(rows) <= 2000)
    paths = Budget(cfg)
    result: dict[str, str | None] = {}
    pos = 0
    size = 0

    def header(prefix: str, side: str) -> str | None:
        nonlocal pos
        require(pos < len(rows) and rows[pos].startswith(prefix))
        value = rows[pos][4:].removesuffix("\t")
        pos += 1
        if value == "/dev/null":
            return None
        require(value and not value.startswith('"'))
        path = value.removeprefix(side + "/")
        require(path and not path_rule(Entry(path, "100644", ""), cfg))
        return path

    while pos < len(rows):
        meta = None
        if rows[pos].startswith("diff --git "):
            meta = rows[pos]
            pos += 1
            first = pos
            while pos < len(rows) and re.fullmatch(
                r"(?:index [a-f0-9]+\.\.[a-f0-9]+(?: 100(?:644|755))?|(?:new file|deleted file) mode 100(?:644|755)|similarity index 100%|rename (?:from|to) .+)",
                rows[pos],
            ):
                pos += 1
            if (
                pos - first in (2, 3)
                and rows[pos - 2].startswith("rename from ")
                and rows[pos - 1].startswith("rename to ")
            ):
                a, b = rows[pos - 2][12:], rows[pos - 1][10:]
                require(
                    meta == f"diff --git a/{a} b/{b}"
                    and a in existing
                    and b not in existing
                )
                for path in (a, b):
                    paths.path(path)
                    require(not path_rule(Entry(path, "100644", ""), cfg))
                body = read(a)
                size += len(body.encode())
                result[a] = None
                result[b] = body
                require(size <= MAX_BYTES and len(result) <= MAX_FILES)
                continue
            require(
                not any(
                    line.startswith(("rename ", "similarity "))
                    for line in rows[first:pos]
                )
            )
        old = header("--- ", "a")
        new = header("+++ ", "b")
        require(old or new)
        if meta:
            require(meta == f"diff --git a/{old or new} b/{new or old}")
        for path in sorted({p for p in (old, new) if p is not None}):
            paths.path(path)
        require(
            (old is None or old in existing)
            and (new is None or new == old or new not in existing)
        )
        original = read(old) if old else ""
        size += len(original.encode())
        require(size <= MAX_BYTES)
        src = lines(original)
        out: list[str] = []
        cursor = 0
        changed = False
        while pos < len(rows) and (match := HUNK.fullmatch(rows[pos])):
            pos += 1
            i, n, j, m = (int(x) if x is not None else 1 for x in match.groups())
            i -= int(n > 0)
            j -= int(m > 0)
            require(cursor <= i <= len(src) and n + m > 0)
            out.extend(src[cursor:i])
            cursor = i
            require(len(out) == j)
            while n or m:
                require(pos < len(rows) and rows[pos][:1] in {" ", "+", "-"})
                tag, text = rows[pos][0], rows[pos][1:] + "\n"
                pos += 1
                if pos < len(rows) and rows[pos] == NO_EOL:
                    pos += 1
                    text = text[:-1]
                if tag != "+":
                    require(n > 0 and cursor < len(src) and src[cursor] == text)
                    cursor += 1
                    n -= 1
                if tag != "-":
                    require(m > 0)
                    out.append(text)
                    m -= 1
                changed |= tag != " "
        out.extend(src[cursor:])
        require(changed and all(line.endswith("\n") for line in out[:-1]))
        body = "".join(out)
        require(new is not None or not out)
        if old and old != new:
            result[old] = None
        if new:
            data = body.encode()
            require(len(data) <= cfg.max_file_bytes and not content_rule(data))
            result[new] = body
        require(len(result) <= MAX_FILES)
    for path in sorted(existing - result.keys()):
        paths.path(path)
    return result
