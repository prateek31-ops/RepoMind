"""Tree-sitter extraction. Only immutable, screened UTF-8 bytes enter the parser."""

from __future__ import annotations

import hashlib
from bisect import bisect_right
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import PurePosixPath
from typing import Any

import tree_sitter_javascript
import tree_sitter_python
import tree_sitter_typescript
from tree_sitter import Language, Node, Parser

Record = dict[str, Any]
GRAMMARS = {
    "python": tree_sitter_python.language,
    "javascript": tree_sitter_javascript.language,
    "jsx": tree_sitter_javascript.language,
    "typescript": tree_sitter_typescript.language_typescript,
    "tsx": tree_sitter_typescript.language_tsx,
}
SUFFIX = {
    ".py": "python",
    ".pyi": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "jsx",
    ".ts": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
    ".tsx": "tsx",
}


def detect(path: str) -> str:
    return SUFFIX.get(PurePosixPath(path).suffix.lower(), "text")


@dataclass(frozen=True)
class Limits:
    parse_bytes: int = 262144
    parse_ms: int = 1500
    syntax_nodes: int = 40000
    syntax_depth: int = 128
    symbols_per_file: int = 300
    chunks_per_file: int = 256
    chunk_bytes: int = 2048


@dataclass
class Extraction:
    status: str = "parsed"
    diagnostics: list[Record] = field(default_factory=list)
    symbols: list[Record] = field(default_factory=list)
    chunks: list[Record] = field(default_factory=list)
    refs: list[Record] = field(default_factory=list)


class Limit(Exception):
    pass


@lru_cache(maxsize=5)
def grammar(lang: str) -> Language:
    return Language(GRAMMARS[lang]())


def child(node: Node, name: str) -> Node | None:
    return node.child_by_field_name(name)


def text(node: Node | None) -> str:
    return (node.text or b"").decode() if node else ""


def span(node: Node) -> Record:
    return {
        "start_byte": node.start_byte,
        "end_byte": node.end_byte,
        "start_line": node.start_point.row + 1,
        "end_line": max(
            node.start_point.row + 1,
            node.end_point.row + int(node.end_point.column != 0),
        ),
    }


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def token(node: Node, name: str) -> bool:
    return any(c.type == name for c in node.children)


def literal(node: Node | None) -> str | None:
    if (
        node
        and node.type in ("string", "template_string")
        and all(
            c.type
            in ("string_fragment", "string_start", "string_content", "string_end")
            for c in node.named_children
        )
    ):
        raw = text(node)
        if raw[:1] in ("'", '"', chr(96)) and raw[-1:] == raw[:1] and "\\" not in raw:
            return raw[1:-1]
    return None


class Adapter:
    def __init__(self, source: bytes, limits: Limits):
        self.source = source
        self.limits = limits
        self.result = Extraction()
        self.cuts: set[int] = set()
        self.exports: set[str] = set()

    def symbol(
        self,
        node: Node,
        parent: int | None,
        name: str | None,
        kind: str,
        *,
        wrap: Node | None = None,
        body: Node | None = None,
        doc: str | None = None,
        exported: bool = False,
        async_fn: bool = False,
    ) -> int | None:
        extent = wrap or node
        if not extent.end_byte > extent.start_byte or (name and len(name) > 256):
            return parent
        symbols = self.result.symbols
        if len(symbols) >= self.limits.symbols_per_file:
            raise Limit("symbol_limit")
        i = len(symbols)
        prefix = symbols[parent]["qualified"] if parent is not None else None
        qualified = f"{prefix}.{name}" if prefix and name else name
        if qualified and len(qualified) > 768:
            raise Limit("qualification_limit")
        stop = body.start_byte if body else node.end_byte
        signature = (
            self.source[node.start_byte : min(stop, node.start_byte + 768)]
            .decode(errors="ignore")
            .strip()
        )
        symbols.append(
            dict(
                ordinal=i,
                kind=kind,
                name=name or None,
                qualified=qualified or None,
                parent=parent,
                exported=exported,
                async_function=async_fn,
                signature=signature,
                documentation=doc[:768] if doc else None,
                fingerprint=sha(self.source[extent.start_byte : extent.end_byte]),
                **span(extent),
            )
        )
        return i

    def ref(
        self,
        node: Node,
        owner: int | None,
        kind: str,
        spec: str | None,
        name: str | None = None,
        alias: str | None = None,
    ) -> None:
        if len(self.result.refs) >= self.limits.symbols_per_file * 4 or any(
            v and len(v) > 512 for v in (spec, name, alias)
        ):
            raise Limit("reference_limit")
        self.result.refs.append(
            dict(
                owner=owner,
                kind=kind,
                specifier=spec,
                name=name,
                alias=alias,
                **span(node),
            )
        )

    def visit(self, n: Node, parent: int | None) -> int | None:
        raise NotImplementedError

    def walk(self, root: Node) -> None:
        if root.descendant_count > self.limits.syntax_nodes:
            raise Limit("node_limit")
        stack: list[tuple[Node, int | None, int]] = [(root, None, 0)]
        while stack:
            n, parent, depth = stack.pop()
            if depth > self.limits.syntax_depth:
                raise Limit("depth_limit")
            if (n.is_error or n.is_missing) and len(self.result.diagnostics) < 16:
                self.result.diagnostics.append(
                    {"code": "missing" if n.is_missing else "syntax_error", **span(n)}
                )
            if not n.is_named:
                continue
            if n.type.endswith(
                ("statement", "declaration", "definition")
            ) or n.type in ("class_body", "block", "statement_block", "comment"):
                self.cuts.add(n.end_byte)
            current = self.visit(n, parent)
            stack.extend((c, current, depth + 1) for c in reversed(n.children))
        if root.has_error:
            self.result.status = "partial"
            if not self.result.diagnostics:
                self.result.diagnostics.append({"code": "syntax_error"})
        for symbol in self.result.symbols:
            if symbol["parent"] is None and symbol["name"] in self.exports:
                symbol["exported"] = True


class PythonAdapter(Adapter):
    def visit(self, n: Node, parent: int | None) -> int | None:
        if n.type in ("function_definition", "class_definition"):
            name = text(child(n, "name"))
            kind = "class" if n.type == "class_definition" else "function"
            if (
                kind == "function"
                and parent is not None
                and self.result.symbols[parent]["kind"] == "class"
            ):
                kind = "constructor" if name == "__init__" else "method"
            body = child(n, "body")
            doc = None
            if body and body.named_child_count:
                first = body.named_children[0]
                if (
                    first.type == "expression_statement"
                    and first.named_children
                    and first.named_children[0].type == "string"
                ):
                    doc = text(first)
            wrap = (
                n.parent if n.parent and n.parent.type == "decorated_definition" else n
            )
            idx = self.symbol(
                n,
                parent,
                name,
                kind,
                wrap=wrap,
                body=body,
                doc=doc,
                exported=parent is None and not name.startswith("_"),
                async_fn=token(n, "async"),
            )
            bases = child(n, "superclasses")
            if bases:
                for base in bases.named_children:
                    if base.type in ("identifier", "attribute"):
                        self.ref(base, idx, "inherits", None, text(base))
            return idx
        if n.type == "assignment":
            left = child(n, "left")
            right = child(n, "right")
            if left and left.type == "identifier":
                name = text(left)
                return self.symbol(
                    n,
                    parent,
                    name,
                    "function"
                    if right and right.type == "lambda"
                    else "constant"
                    if name.isupper()
                    else "variable",
                    body=right,
                    exported=parent is None and not name.startswith("_"),
                )
        if n.type in ("import_statement", "import_from_statement"):
            module = text(child(n, "module_name"))
            for value in n.children_by_field_name("name"):
                key = text(child(value, "name") or value)
                self.ref(
                    n,
                    parent,
                    "import",
                    module or key,
                    key if module else None,
                    text(child(value, "alias")) or None,
                )
            if token(n, "wildcard_import"):
                self.ref(n, parent, "import", module, "*")
        if n.type == "call":
            fn = child(n, "function")
            name = text(fn)
            if name in ("__import__", "importlib.import_module"):
                self.ref(n, parent, "dynamic", None)
            elif fn and fn.type == "identifier":
                self.ref(n, parent, "call", None, name)
        return parent


DECL = {
    "function_declaration": "function",
    "generator_function_declaration": "function",
    "function_signature": "overload",
    "class_declaration": "class",
    "abstract_class_declaration": "class",
    "interface_declaration": "interface",
    "type_alias_declaration": "type",
    "enum_declaration": "enum",
    "method_definition": "method",
    "method_signature": "method",
    "abstract_method_signature": "method",
    "public_field_definition": "field",
    "field_definition": "field",
    "property_signature": "field",
}
EXPRESSIONS = {"arrow_function", "function_expression", "generator_function", "class"}


class ScriptAdapter(Adapter):
    def imports(self, n: Node, parent: int | None) -> None:
        src = literal(child(n, "source"))
        export = n.type == "export_statement"
        kind = "reexport" if export else "type_import" if token(n, "type") else "import"
        bindings: list[tuple[str, str | None, str]] = []
        for clause in n.named_children:
            if clause.type not in (
                "import_clause",
                "export_clause",
                "namespace_export",
            ):
                continue
            for item in clause.named_children:
                if item.type == "identifier":
                    bindings.append(("*" if export else "default", text(item), kind))
                elif item.type == "namespace_import":
                    bindings.append(("*", text(item.named_children[-1]), kind))
                else:
                    for binding in (
                        item.named_children if item.type == "named_imports" else [item]
                    ):
                        if binding.type in ("import_specifier", "export_specifier"):
                            name = text(child(binding, "name"))
                            alias = text(child(binding, "alias")) or None
                            bindings.append(
                                (
                                    name,
                                    alias,
                                    "type_import"
                                    if token(binding, "type") and not export
                                    else kind,
                                )
                            )
                            if export and not src:
                                self.exports.add(name)
        if child(n, "source"):
            for imported, local, relation in bindings or [("", None, kind)]:
                self.ref(n, parent, relation, src, imported or None, local)

    def visit(self, n: Node, parent: int | None) -> int | None:
        up = n.parent
        if n.type in ("import_statement", "export_statement"):
            self.imports(n, parent)
        if n.type == "call_expression":
            fn = child(n, "function")
            target = text(fn)
            if target in ("require", "import"):
                args = child(n, "arguments")
                spec = (
                    literal(args.named_children[0])
                    if args and args.named_child_count == 1
                    else None
                )
                alias = None
                if (
                    up
                    and up.type == "variable_declarator"
                    and (identifier := child(up, "name"))
                    and identifier.type == "identifier"
                ):
                    alias = text(child(up, "name"))
                self.ref(
                    n,
                    parent,
                    "require" if target == "require" else "dynamic",
                    spec,
                    None,
                    alias,
                )
            elif fn and fn.type == "identifier":
                self.ref(n, parent, "call", None, target)
        if n.type == "assignment_expression":
            left = text(child(n, "left"))
            right = child(n, "right")
            if left == "module.exports" or left.startswith(
                ("exports.", "module.exports.")
            ):
                if right and right.type == "identifier":
                    self.exports.add(text(right))
                elif right and right.type == "object":
                    self.exports.update(
                        text(c)
                        for c in right.named_children
                        if c.type == "shorthand_property_identifier"
                    )
                elif right and right.type in EXPRESSIONS:
                    return self.symbol(
                        n,
                        parent,
                        left.split(".")[-1] if left != "module.exports" else None,
                        "function",
                        body=child(right, "body"),
                        exported=True,
                        async_fn=token(right, "async"),
                    )
        kind = DECL.get(n.type)
        name = text(child(n, "name") or child(n, "property"))
        wrap = n
        value = child(n, "value")
        function = n
        if n.type == "variable_declarator" and up:
            ident = child(n, "name")
            if not ident or ident.type != "identifier":
                return parent
            if up.named_child_count == 1:
                wrap = up
            kind = "constant" if token(up, "const") else "variable"
        if n.type in EXPRESSIONS:
            if (
                up
                and up.type
                in (
                    "variable_declarator",
                    "public_field_definition",
                    "field_definition",
                    "assignment_expression",
                )
                and parent is not None
            ):
                return parent
            kind = "class" if n.type == "class" else "function"
        if not kind:
            return parent
        if value and value.type in EXPRESSIONS:
            function = value
            kind = "class" if value.type == "class" else "function"
        if kind == "method" and name == "constructor":
            kind = "constructor"
        outer = wrap.parent
        if outer and outer.type == "lexical_declaration":
            outer = outer.parent
        exported = bool(outer and outer.type == "export_statement")
        if exported and outer and wrap.parent == outer:
            wrap = outer
        previous = wrap.prev_named_sibling
        doc = (
            text(previous)
            if previous
            and previous.type == "comment"
            and text(previous).startswith("/**")
            else None
        )
        idx = self.symbol(
            n,
            parent,
            name or None,
            kind,
            wrap=wrap,
            body=child(function, "body") or value,
            doc=doc,
            exported=exported,
            async_fn=token(function, "async"),
        )
        for heritage in function.named_children:
            if heritage.type in ("class_heritage", "extends_type_clause"):
                for clause in heritage.named_children:
                    for base in (
                        clause.named_children
                        if clause.type in ("extends_clause", "implements_clause")
                        else [clause]
                    ):
                        if base.type in (
                            "identifier",
                            "type_identifier",
                            "member_expression",
                            "generic_type",
                        ):
                            self.ref(
                                base,
                                idx,
                                "implements"
                                if clause.type == "implements_clause"
                                else "inherits",
                                None,
                                text(base),
                            )
        return idx


def chunk(
    data: bytes, symbols: list[Record], cuts: set[int], limits: Limits, fallback: bool
) -> list[Record]:
    """Partition the file. Keep complete declarations, then split on statements, lines and UTF-8 boundaries."""
    newlines = [i for i, b in enumerate(data) if b == 10]
    boundaries = sorted(cuts)
    result: list[Record] = []
    maximum = limits.chunk_bytes

    def emit(start: int, stop: int, owner: int | None, kind: str) -> None:
        while start < stop:
            end = min(start + maximum, stop)
            method = kind
            if end < stop:
                index = bisect_right(boundaries, end)
                if index and boundaries[index - 1] > start:
                    end = boundaries[index - 1]
                    method = "statement"
                else:
                    pos = data.rfind(b"\n", start, end)
                    if pos >= start:
                        end = pos + 1
                    else:
                        while data[end] & 192 == 128:
                            end -= 1
                    method = "text" if fallback else "window"
            if data[start:end].strip():
                if len(result) >= limits.chunks_per_file:
                    raise Limit("chunk_limit")
                result.append(
                    dict(
                        ordinal=len(result),
                        symbol=owner,
                        kind=method,
                        start_byte=start,
                        end_byte=end,
                        start_line=1 + bisect_right(newlines, start - 1),
                        end_line=1 + bisect_right(newlines, end - 2),
                        fingerprint=sha(data[start:end]),
                    )
                )
            start = end

    def partition(start: int, end: int, owner: int | None) -> None:
        if owner is not None and end - start <= maximum:
            emit(start, end, owner, "symbol")
            return
        kind = "text" if fallback else "module" if owner is None else "fragment"
        for s in symbols:
            if s["parent"] == owner and start <= s["start_byte"] < s["end_byte"] <= end:
                emit(start, s["start_byte"], owner, kind)
                partition(s["start_byte"], s["end_byte"], s["ordinal"])
                start = s["end_byte"]
        emit(start, end, owner, kind)

    partition(0, len(data), None)
    return result


def extract(lang: str, data: bytes, limits: Limits) -> Extraction:
    if len(data) > limits.parse_bytes:
        return Extraction("limited", [{"code": "size_limit"}])
    try:
        if lang not in GRAMMARS:
            return Extraction(
                "unsupported",
                [{"code": "unsupported"}],
                chunks=chunk(data, [], set(), limits, True),
            )
        parser = Parser(grammar(lang))
        tree = parser.parse(data)
        adapter = (PythonAdapter if lang == "python" else ScriptAdapter)(data, limits)
        adapter.walk(tree.root_node)
        result = adapter.result
        result.chunks = chunk(data, result.symbols, adapter.cuts, limits, False)
        return result
    except Limit as exc:
        return Extraction("limited", [{"code": str(exc)}])
