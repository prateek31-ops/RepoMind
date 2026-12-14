"""Generate deterministic, self-authored bare SHA-1 fixtures. Never open imported Git worktrees."""

import hashlib
import json
import os
import subprocess
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / ".local" / "phase3"


def project() -> dict[str, bytes]:
    return {
        "billing/__init__.py": b"from .orders import total\n",
        "billing/orders.py": b"from .rates import tax as vat\nfrom .audit import log\n\ndef total(price):\n    log(price)\n    return price + vat(price)\n",
        "billing/rates.py": b"def tax(price):\n    return price / 5\n",
        "billing/audit.py": b"from .orders import total\ndef log(price):\n    print(price)\n",
        "cli.py": b"from billing.orders import total\nprint(total(12))\n",
        "tsconfig.json": b'{"compilerOptions":{"paths":{"@ui/*":["ui/*"]}}}',
        "ui/index.ts": b'export {Invoice} from "./invoice"\n',
        "ui/model.ts": b"export interface Order { price: number }\n",
        "ui/invoice.tsx": b'import type {Order} from "@ui/model"\nimport {format} from "./format"\nexport const Invoice = (order: Order) => <p>{format(order.price)}</p>\n',
        "ui/format.js": b"export function format(value) {return String(value)}\n",
        "app.jsx": b'import {Invoice} from "./ui"\nexport const App = () => <Invoice price={12}/>\n',
        "tools.js": b'const ui = require("./ui"); require(plugin); import("./missing");\n',
        "broken.py": b"def unfinished(\n",
        "README.md": b"# Billing\n",
    }


def atlas(count: int) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for i in range(count):
        j = (i + 1) % count
        files[f"rate{i}.py"] = (
            f"from rate{j} import price{j}\n\n"
            f"class Plan{i}:\n    def quote(self, value):\n        return price{j}(value)\n\n"
            f"def price{i}(value):\n    return value * {i + 1}\n"
        ).encode()
        ext = ("js", "ts", "jsx", "tsx")[i % 4]
        files[f"view{i}.{ext}"] = (
            f'import {{format{j}}} from "./view{j}"\n'
            f"export function format{i}(v) {{return String(v + {i})}}\n"
            f"export const render{i} = v => "
            + (f"<p>{{format{j}(v)}}</p>" if ext.endswith("x") else f"format{j}(v)")
            + "\n"
        ).encode()
    return files


def generate(folder: Path, count: int = 0, packed: bool = False) -> None:
    (folder / "objects" / "pack").mkdir(parents=True)
    (folder / "refs" / "heads").mkdir(parents=True)

    def put(kind: str, data: bytes) -> bytes:
        raw = f"{kind} {len(data)}\0".encode() + data
        key = hashlib.sha1(raw, usedforsecurity=False).hexdigest()
        file = folder / "objects" / key[:2] / key[2:]
        file.parent.mkdir(exist_ok=True)
        file.write_bytes(zlib.compress(raw))
        return bytes.fromhex(key)

    def tree(files: dict[str, bytes]) -> bytes:
        names = {path.partition("/")[0] for path in files}
        rows = []
        for name in sorted(names, key=lambda n: n + ("/" if n not in files else "")):
            if name not in files:
                mode = "40000"
                key = tree(
                    {
                        p[len(name) + 1 :]: d
                        for p, d in files.items()
                        if p.startswith(name + "/")
                    }
                )
            elif name == "external":
                mode, key = "160000", bytes.fromhex("1" * 40)
            else:
                mode = "120000" if name == "link" else "100644"
                key = put("blob", files[name])
            rows.append(mode.encode() + b" " + name.encode() + b"\0" + key)
        return put("tree", b"".join(rows))

    def commit(branch: str, files: dict[str, bytes], parent: str = "") -> str:
        actor = "Fixture <fixture@example.org> 1700000000 +0000"
        lines = ["tree " + tree(files).hex()]
        if parent:
            lines.append("parent " + parent)
        lines.extend(["author " + actor, "committer " + actor, "", branch, ""])
        key = put("commit", "\n".join(lines).encode()).hex()
        (folder / "refs" / "heads" / branch).write_text(
            key + "\n", encoding="ascii", newline="\n"
        )
        return key

    if folder.name in ("portal", "agentlab"):
        source = Path(__file__).resolve().parents[1] / "evals" / (folder.name + ".json")
        commit(
            "main",
            {
                path: data.encode()
                for path, data in json.loads(source.read_text("utf8")).items()
            },
        )
        (folder / "HEAD").write_bytes(b"ref: refs/heads/main\n")
        return
    if folder.name == "project" or folder.name.startswith("atlas"):
        files = project() if not count else atlas(count)
        base = commit("base", files)
        if count:
            edited = files.copy()
            for path in list(files)[: count // 5]:
                edited[path] = (
                    files[path]
                    .replace(b"value * ", b"value * 2 + ")
                    .replace(b"String(v + ", b"String(2 * v + ")
                )
                files[path] += b"\n"
            commit("edited", edited, base)
        else:
            files["billing/ledger.py"] = files.pop("billing/audit.py")
            del files["ui/format.js"]
            files["billing/rates.py"] = b"def duty(price):\n    return price / 6\n"
            files["billing/currency.py"] = b'CODE = "EUR"\n'
        commit("main", files, base)
        (folder / "HEAD").write_bytes(b"ref: refs/heads/main\n")
        return
    files = {
        "src/hello.py": b"print('first')\n",
        "src/stable.py": b"answer = 42\n",
        "old.txt": b"rename me\n",
        "gone.txt": b"remove\n",
        "empty": b"",
        "src/你好 world.md": "hello 🌍\n".encode(),
        ".env": b"DEMO=unsafe\n",
        "key.py": b"api_key = 'fixture-canary-never-store'\n",
        "vendor/tool.js": b"skip",
        "dist/build.js": b"skip",
        "external": b"",
        "link": b"../../outside",
        "raw.bin": b"\x00\x12",
        "unknown.txt": b"\xff",
        ".gitignore": b"ignored/\n!.env\n",
        "ignored/x": b"skip",
        "src/.gitignore": b"*.bak\n",
        "src/old.bak": b"skip",
        "large": b"x" * 530000,
        "bundle.min.js": b"skip",
        "script.py": b"raise RuntimeError('never execute')\n",
    }
    if count:
        files = {
            f"src/{n % 10}/mod_{n:04}.py": (
                f"value = {n}\n" + "# stable text for ingestion\n" * 72
            ).encode()
            for n in range(count)
        }
        files[".env"] = b"skip"
        files["dist/main.js"] = b"skip"
    base = commit("base", files)
    if count:
        for n in range(count // 20):
            files[f"src/{n % 10}/mod_{n:04}.py"] += b"# revision\n"
    else:
        files["new.txt"] = files.pop("old.txt")
        del files["gone.txt"]
        files["added.txt"] = b"created\n"
        files["src/hello.py"] = b"print('second')\n"
    commit("main", files, base)
    commit("unsafe", {"../bad": b"skip"}, base)
    (folder / "HEAD").write_bytes(b"ref: refs/heads/main\n")
    if packed:
        # This directory was generated above in a fresh TemporaryDirectory.
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_TERMINAL_PROMPT="0",
        )
        subprocess.run(
            ["git", "--git-dir=" + str(folder), "repack", "-adq"],
            check=True,
            env=env,
            timeout=30,
        )
        subprocess.run(
            ["git", "--git-dir=" + str(folder), "pack-refs", "--all"],
            check=True,
            env=env,
            timeout=30,
        )


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    for name, count in (
        ("sample", 0),
        ("packed", 0),
        ("small", 100),
        ("medium", 1000),
        ("project", 0),
        ("portal", 0),
        ("agentlab", 0),
        ("atlas20", 20),
        ("atlas200", 200),
        ("atlas20edit", 20),
        ("atlas200edit", 200),
    ):
        if (ROOT / name).exists():
            continue
        with tempfile.TemporaryDirectory(dir=ROOT.parent) as temp:
            target = Path(temp) / name
            generate(target, count, name == "packed")
            target.rename(ROOT / name)
        print("Generated", name)
