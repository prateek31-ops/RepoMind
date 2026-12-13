import hashlib

import pytest

from repomind.analysis import VERSIONS, profile
from repomind.dependencies import components, mapping, resolve
from repomind.parser_pool import ParserProcess
from repomind.sources import Failure
from repomind.syntax import Extraction, Limits, detect, extract


def parse(path: str, source: str, **kwargs: int) -> Extraction:
    return extract(detect(path), source.encode(), Limits(**kwargs))


def test_nested_decorators_unicode_and_ranges() -> None:
    data = '# π\n@wrap\nclass Café(Base):\n    """menu"""\n    def __init__(self): pass\n    async def pour(self,\n                   amount):\n        def brew(): pass\n        return brew()\n'
    result = parse("menu.py", data)
    assert result.status == "parsed"
    cls, ctor, method, nested = result.symbols
    assert cls["start_byte"] == 5 and cls["start_line"] == 2 and cls["end_line"] == 9
    assert data.encode()[cls["start_byte"] : cls["end_byte"]].decode() == data[4:-1]
    assert cls["documentation"] == '"""menu"""' and cls["exported"]
    assert ctor["kind"] == "constructor" and method["async_function"]
    assert method["qualified"] == "Café.pour" and method["kind"] == "method"
    assert method["start_line"] == 6 and "amount" in method["signature"]
    assert nested["qualified"] == "Café.pour.brew" and nested["parent"] == 2
    assert result.refs[0]["kind"] == "inherits"


@pytest.mark.parametrize(("ext", "body"), [("jsx", "v"), ("tsx", "(v: number)")])
def test_views(ext: str, body: str) -> None:
    unit = parse(
        "a." + ext,
        "/** render */\nexport const Panel = async " + body + " => <p>{v}</p>",
    )
    assert unit.status == "parsed"
    (symbol,) = unit.symbols
    assert symbol["async_function"] and symbol["exported"] and symbol["name"] == "Panel"
    assert symbol["kind"] == "function" and symbol["documentation"] == "/** render */"


def test_script_types_and_anonymity() -> None:
    unit = parse(
        "index.ts",
        """export interface Shape { area(): number }
type Size = string | number
enum Axis { X, Y }
class Box implements Shape { constructor(){} area(){ return 1 } }
function scale(v:string):string;
function scale(v:number):number;
function scale(v:Size){ return v }
[1].map(x => x)
""",
    )
    assert [s["kind"] for s in unit.symbols] == [
        "interface",
        "method",
        "type",
        "enum",
        "class",
        "constructor",
        "method",
        "overload",
        "overload",
        "function",
        "function",
    ]
    assert unit.symbols[-1]["qualified"] is None
    assert len({s["ordinal"] for s in unit.symbols if s["name"] == "scale"}) == 3
    assert unit.refs[0]["kind"] == "implements"


@pytest.mark.parametrize(
    ("body", "limits", "code"),
    [
        ("def bad(", "", "syntax_error"),
        ("a" * 400, {"parse_bytes": 100}, "size_limit"),
        ("(" * 210 + "0" + ")" * 210, {}, "depth_limit"),
        ("1+2+3", {"syntax_nodes": 4}, "node_limit"),
        ("x=1\ny=2", {"symbols_per_file": 1}, "symbol_limit"),
        ("x=1\ny=2", {"chunks_per_file": 1}, "chunk_limit"),
    ],
)
def test_invalid_and_limits(body: str, limits: dict[str, int] | str, code: str) -> None:
    result = parse("a.py", body, **(limits if isinstance(limits, dict) else {}))
    assert result.status == ("partial" if code == "syntax_error" else "limited")
    assert result.diagnostics[0]["code"] == code and body not in str(result.diagnostics)


def test_partition_versus_fixed_width() -> None:
    body = (
        "# about\n" * 14
        + "def price(x):\n    return x + 123\n"
        + "def tax(x):\n    return x / 5\n"
    )
    unit = parse("a.py", body, chunk_bytes=128)
    price = unit.symbols[0]
    assert price["start_byte"] < 128 < price["end_byte"]
    assert [
        (c["start_byte"], c["end_byte"]) for c in unit.chunks if c["kind"] == "symbol"
    ] == [(s["start_byte"], s["end_byte"]) for s in unit.symbols]
    huge = (
        "def large():\n"
        + "    print('λ')\n" * 40
        + "    return '"
        + ("🌍" * 160)
        + "'\n"
    )
    chunks = parse("a.py", huge, chunk_bytes=128).chunks
    assert len(chunks) > 6 and any(c["kind"] == "statement" for c in chunks)
    assert chunks == parse("a.py", huge, chunk_bytes=128).chunks
    cursor = 0
    for c in chunks:
        assert not huge.encode()[cursor : c["start_byte"]].strip()
        data = huge.encode()[c["start_byte"] : c["end_byte"]]
        assert len(data) <= 128 and data.decode() and c["symbol"] == 0
        assert hashlib.sha256(data).hexdigest() == c["fingerprint"]
        cursor = c["end_byte"]
    assert not huge.encode()[cursor:].strip()
    text = parse("notes.md", "heading\n" * 20, chunk_bytes=128)
    assert text.status == "unsupported" and all(
        c["kind"] == "text" for c in text.chunks
    )


def test_resolution_and_confidence() -> None:
    sources = {
        "pkg/module.py": "from ..bad import value\nfrom . import dep\nfrom .dep import x as y\ny()\nimport json\n",
        "pkg/dep.py": "from pkg.module import missing\ndef x(): pass\n",
        "ui/index.ts": 'export {x as price} from "./util"',
        "ui/util.ts": "export const x=1; export interface Box {}",
        "a.ts": 'import type {Box} from "@/util"; import {price} from "./ui"; import "./b"; import "react";',
        "b.ts": "export const answer=42",
        "b.js": "module.exports = value",
        "lib.js": 'const m=require("./ui"); require(expr); import("./ui"); require("../outside")',
    }
    files = {path: parse(path, body) for path, body in sources.items()}
    config = b'{"compilerOptions":{"paths":{"@/*":["ui/*"]}}}'
    links = resolve(files, config, 200)
    facts = {(e.kind, e.resolution, e.rule) for e in links}
    assert {
        ("type_import", "heuristic", "tsconfig_paths"),
        ("call", "heuristic", "static_name"),
        ("import", "exact", "python_submodule"),
        ("import", "unresolved", "export_not_found"),
        ("require", "exact", "relative"),
        ("import", "ambiguous", "multiple_modules"),
        ("dynamic", "dynamic", "runtime_expression"),
        ("require", "dynamic", "runtime_expression"),
        ("import", "external", "bare_package"),
        ("reexport", "exact", "relative"),
    } <= facts
    assert any(
        e.evidence.get("alias") == "y" and e.target == ("pkg/dep.py", None)
        for e in links
    )
    assert any(
        e.evidence.get("specifier") == "@/util" and e.target is None
        for e in resolve(files, b"{}", 200)
    )
    assert not mapping(b"[" * 10000) and not mapping(b" " * 65537)
    with pytest.raises(Failure):
        resolve(files, config, 1)


def test_cycles_and_self_loops() -> None:
    files = {
        name + ".py": parse("a.py", "import " + target)
        for name, target in zip("abcde", "bacee", strict=True)
    }
    labels = components(resolve(files, b"", 20))
    assert labels["a.py", None] == labels["b.py", None]
    assert ("d.py", None) not in labels and len(set(labels.values())) == 3


def test_version_invalidation(monkeypatch: pytest.MonkeyPatch) -> None:
    revision = profile(Limits())
    assert profile(Limits(chunk_bytes=512)) != revision
    monkeypatch.setitem(VERSIONS, "tree-sitter-python", "changed")
    assert profile(Limits()) != revision


def test_child_recovers_and_enforces_time() -> None:
    with ParserProcess(Limits()) as parser:
        assert (
            parser.run("python", b"raise Exception('never executed')").status
            == "parsed"
        )
        assert parser.run("typescript", b"const s = 1;").status == "parsed"
    with ParserProcess(Limits(parse_ms=1)) as parser, pytest.raises(Failure) as failure:
        parser.run("python", b"x=1\n" * 60000)
    assert failure.value.code == "parse_timeout"
