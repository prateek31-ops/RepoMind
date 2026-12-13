"""Generate deterministic, self-authored bare SHA-1 fixtures. Never open imported Git worktrees."""

import hashlib
import os
import subprocess
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / ".local" / "phase3"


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
    for name, count in (("sample", 0), ("packed", 0), ("small", 100), ("medium", 1000)):
        if (ROOT / name).exists():
            continue
        with tempfile.TemporaryDirectory(dir=ROOT.parent) as temp:
            target = Path(temp) / name
            generate(target, count, name == "packed")
            target.rename(ROOT / name)
        print("Generated", name)
