"""Snapshot-wide resolution. No filesystem lookups or runtime module loading."""

import json
import posixpath
from collections import defaultdict
from dataclasses import dataclass

from repomind.sources import Failure
from repomind.syntax import Extraction, Record, detect

type Vertex = tuple[str, int | None]
IMPORTS = ("import", "type_import", "reexport", "require", "dynamic")
SCRIPT = (".ts", ".tsx", ".js", ".jsx", ".mts", ".cts", ".mjs", ".cjs")


@dataclass(frozen=True)
class Link:
    source: Vertex
    target: Vertex | None
    kind: str
    resolution: str
    rule: str
    evidence: Record


def mapping(data: bytes) -> dict[str, list[str]]:
    if not data or len(data) > 65536:
        return {}
    try:
        config = json.loads(data)
        options = config["compilerOptions"]
        base = options.get("baseUrl", ".")
        paths = options["paths"]
        if not isinstance(base, str) or not isinstance(paths, dict) or len(paths) > 64:
            return {}
        return {
            key: [
                posixpath.join(base, v)
                for v in values
                if isinstance(v, str) and len(v) <= 256 and v.count("*") <= 1
            ]
            for key, values in paths.items()
            if isinstance(values, list)
            and len(values) <= 8
            and key.count("*") <= 1
            and len(key) <= 256
        }
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return {}


def mapped(spec: str, paths: dict[str, list[str]]) -> list[str]:
    roots = []
    for pattern, values in paths.items():
        before, star, after = pattern.partition("*")
        if not star and spec == pattern:
            roots.extend(values)
        elif star and spec.startswith(before) and spec.endswith(after):
            middle = spec[len(before) : len(spec) - len(after)]
            roots.extend(v.replace("*", middle) for v in values)
    return roots


def candidates(root: str, python: bool) -> list[str]:
    root = posixpath.normpath(root)
    if root == ".." or root.startswith(("../", "/")) or "\\" in root:
        return []
    if python:
        return [
            root + ".py",
            root + "/__init__.py",
            root + ".pyi",
            root + "/__init__.pyi",
        ]
    if root.endswith(SCRIPT):
        return [root]
    return [root] + [root + tail + ext for tail in ("", "/index") for ext in SCRIPT]


def locate(
    files: dict[str, Extraction],
    path: str,
    ref: Record,
    paths: dict[str, list[str]],
    roots: set[str],
) -> tuple[str | None, str, str]:
    spec = ref["specifier"]
    name = ref["name"]
    if ref["kind"] == "dynamic" or not spec:
        return None, "dynamic", "runtime_expression"
    folder = posixpath.dirname(path)
    python = detect(path) == "python"
    rule = "relative"
    if python:
        suffix = spec.lstrip(".")
        dots = len(spec) - len(suffix)
        base = folder if dots else ""
        for _ in range(max(0, dots - 1)):
            if not base:
                return None, "unresolved", "outside_package"
            base = posixpath.dirname(base)
        root = posixpath.join(base, suffix.replace(".", "/"))
        if not dots:
            rule = "python_root"
        if name and name != "*":
            sub = posixpath.join(root, name)
            if any(p in files for p in candidates(sub, True)):
                root = sub
                rule = "python_submodule"
        search = [root]
    elif spec.startswith(("./", "../")):
        search = [posixpath.join(folder, spec)]
    elif spec.startswith(("/", "\\")):
        return None, "unresolved", "absolute_path"
    else:
        search = mapped(spec, paths)
        if not search:
            return None, "external", "bare_package"
        rule = "tsconfig_paths"
    hits = {p for base in search for p in candidates(base, python) if p in files}
    if len(hits) > 1:
        return None, "ambiguous", "multiple_modules"
    if not hits:
        if python and not spec.startswith(".") and spec.split(".")[0] not in roots:
            return None, "external", "outside_manifest"
        return None, "unresolved", "module_missing"
    return hits.pop(), "heuristic" if rule == "tsconfig_paths" else "exact", rule


def resolve(files: dict[str, Extraction], config: bytes, maximum: int) -> list[Link]:
    paths = mapping(config)
    roots = {p.split("/")[0].split(".")[0] for p in files}
    declarations: dict[tuple[str, str], list[int]] = defaultdict(list)
    bindings: dict[tuple[str, str], list[Vertex]] = defaultdict(list)
    links: list[Link] = []

    def add(link: Link) -> None:
        if len(links) >= maximum:
            raise Failure("edge_limit")
        links.append(link)

    for path in sorted(files):
        for symbol in files[path].symbols:
            node = (path, symbol["ordinal"])
            if symbol["parent"] is None and symbol["name"]:
                declarations[path, symbol["name"]].append(symbol["ordinal"])
            ev = {
                k: symbol[k]
                for k in ("start_line", "end_line", "start_byte", "end_byte", "name")
            }
            add(
                Link(
                    (path, symbol["parent"]),
                    node,
                    "contains",
                    "exact",
                    "syntax_parent",
                    ev,
                )
            )
            if symbol["exported"]:
                visibility = "heuristic" if detect(path) == "python" else "exact"
                add(
                    Link(
                        (path, None),
                        node,
                        "exports",
                        visibility,
                        "public_name" if visibility == "heuristic" else "export_syntax",
                        ev,
                    )
                )
    for path in sorted(files):
        for ref in files[path].refs:
            if ref["kind"] not in IMPORTS:
                continue
            target, status, rule = locate(files, path, ref, paths, roots)
            evidence = dict(ref)
            name = ref["name"]
            if (
                target
                and name
                and name not in ("*", "default")
                and rule != "python_submodule"
            ):
                matches = declarations.get((target, name), [])
                if detect(target) != "python":
                    matches = [
                        i for i in matches if files[target].symbols[i]["exported"]
                    ]
                evidence["module"] = target
                if len(matches) == 1:
                    evidence["target_symbol"] = matches[0]
                    bindings[path, ref["alias"] or name].append((target, matches[0]))
                elif len(matches) > 1:
                    status, rule, target = "ambiguous", "multiple_declarations", None
                elif not any(
                    r["kind"] == "reexport" and (r["alias"] or r["name"]) == name
                    for r in files[target].refs
                ):
                    status, rule, target = "unresolved", "export_not_found", None
            add(
                Link(
                    (path, None),
                    (target, None) if target else None,
                    ref["kind"],
                    status,
                    rule,
                    evidence,
                )
            )
    for path in sorted(files):
        for ref in files[path].refs:
            if ref["kind"] in IMPORTS:
                continue
            name = ref["name"]
            options: list[Vertex] = [
                (path, i) for i in declarations.get((path, name), [])
            ]
            options.extend(bindings.get((path, name), []))
            selected = options[0] if len(options) == 1 else None
            status = (
                "heuristic" if selected else "ambiguous" if options else "unresolved"
            )
            add(
                Link(
                    (path, ref["owner"]),
                    selected,
                    ref["kind"],
                    status,
                    "static_name" if selected else "no_unique_binding",
                    ref,
                )
            )
    return links


def components(edges: list[Link]) -> dict[Vertex, int]:
    """Iterative Kosaraju pass. Only cyclic components receive labels."""
    out: dict[Vertex, list[Vertex]] = defaultdict(list)
    incoming: dict[Vertex, list[Vertex]] = defaultdict(list)
    for edge in edges:
        if edge.target and edge.kind not in ("contains", "exports"):
            out[edge.source].append(edge.target)
            incoming[edge.target].append(edge.source)
    order = []
    seen: set[Vertex] = set()
    for root in list(out):
        stack = [(root, False)]
        while stack:
            node, done = stack.pop()
            if done:
                order.append(node)
            elif node not in seen:
                seen.add(node)
                stack.append((node, True))
                stack.extend((n, False) for n in out.get(node, []))
    result: dict[Vertex, int] = {}
    group = 0
    for root in reversed(order):
        if root not in seen:
            continue
        pending = [root]
        members = []
        while pending:
            node = pending.pop()
            if node in seen:
                seen.remove(node)
                members.append(node)
                pending.extend(incoming.get(node, []))
        if len(members) > 1 or root in out.get(root, []):
            group += 1
            result.update((n, group) for n in members)
    return result
