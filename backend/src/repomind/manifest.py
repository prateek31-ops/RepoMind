"""Deterministic policy and repository-local invalidation, independent of SQL and Celery."""

import hashlib
import json
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from pathspec import GitIgnoreSpec

from repomind.config import Settings
from repomind.screening import sensitive
from repomind.sources import Entry, Failure, Reader, git_hash

BLOCKED = set(
    ".git .svn .hg .ssh .aws .gnupg .kube node_modules bower_components vendor vendors deps third_party dist build target out bin obj .next .nuxt .gradle .idea __pycache__ .cache .venv venv .tox .mypy_cache .pytest_cache coverage .terraform".split()
)
SENSITIVE = set(
    "credentials credentials.json credentials.yml secrets.json secrets.yml secrets.yaml .netrc .npmrc .pypirc .git-credentials .gitmodules id_rsa id_ed25519 id_dsa known_hosts kubeconfig .htpasswd".split()
)
BINARY = set(
    "png jpg jpeg gif bmp webp ico pdf zip tgz gz tar xz 7z bz2 mp4 mov wav mp3 webm exe dll so a o jar class wasm pyc sqlite db woff woff2 ttf".split()
)
LANG = dict(
    py="Python",
    js="JavaScript",
    jsx="JSX",
    ts="TypeScript",
    tsx="TSX",
    md="Markdown",
    css="CSS",
    html="HTML",
    json="JSON",
    go="Go",
    rs="Rust",
    java="Java",
    c="C",
    cpp="C++",
    yml="YAML",
    yaml="YAML",
    sh="Shell",
    sql="SQL",
    toml="TOML",
)


def path_rule(entry: Entry, settings: Settings) -> str | None:
    if entry.mode not in {"100644", "100755"}:
        return {"120000": "symlink", "160000": "submodule"}.get(entry.mode, "special")
    path = entry.path.casefold()
    parts = path.split("/")
    name = parts[-1]
    if BLOCKED.intersection(parts):
        return "dependency_or_build"
    if (
        SENSITIVE.intersection(parts)
        or any(
            p.startswith(
                (
                    ".env",
                    ".secret",
                    "credentials.",
                    "service-account.",
                    "service_account.",
                )
            )
            for p in parts
        )
        or name.endswith(
            (
                ".pem",
                ".key",
                ".p12",
                ".pfx",
                ".jks",
                ".kdbx",
                ".env",
                ".keystore",
                ".tfstate",
            )
        )
        or sensitive(entry.path.encode())
    ):
        return "sensitive_path"
    if name.endswith(
        (".min.js", ".min.css", ".map", ".generated.ts", ".pb.go", ".lock")
    ) or name in {"package-lock.json", "yarn.lock", "pnpm-lock.yaml"}:
        return "generated"
    if name.rsplit(".", 1)[-1] in BINARY:
        return "binary"
    if entry.size is not None and entry.size > settings.max_file_bytes:
        return "oversize"
    return None


def content_rule(data: bytes) -> str | None:
    if re.search(rb"[\x00-\x08\x0b\x0e-\x1f\x7f]", data):
        return "binary"
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return "encoding"
    if data.startswith(b"version https://git-lfs.github.com/spec/"):
        return "lfs"
    if sensitive(data):
        return "secret"
    if re.search(rb"(?i)@generated\b|code generated .*do not edit", data[:1024]):
        return "generated"
    return None


def policy(settings: Settings) -> str:
    return hashlib.sha256(
        json.dumps(
            [
                "source-v3",
                settings.max_file_bytes,
                settings.source_excludes,
                settings.max_depth,
                settings.max_entries,
                settings.source_bytes,
            ]
        ).encode()
    ).hexdigest()


@dataclass(frozen=True)
class Artifact:
    oid: str
    digest: str
    size: int


@dataclass(frozen=True)
class Invalidation:
    path: str
    kind: str
    old_path: str | None = None


def changes(old: dict[str, Artifact], new: dict[str, Artifact]) -> list[Invalidation]:
    removed: dict[str, list[str]] = defaultdict(list)
    added = Counter(new[path].digest for path in new.keys() - old.keys())
    for path in old.keys() - new.keys():
        removed[old[path].digest].append(path)
    records = []
    for path, item in new.items():
        candidates = removed[item.digest]
        if path in old:
            records.append(
                Invalidation(
                    path, "unchanged" if old[path].digest == item.digest else "modified"
                )
            )
        elif len(candidates) == 1 and added[item.digest] == 1:
            records.append(Invalidation(path, "renamed", candidates.pop()))
        else:
            records.append(Invalidation(path, "added"))
    records.extend(
        Invalidation(p, "deleted") for paths in removed.values() for p in paths
    )
    return sorted(records, key=lambda r: r.path)


@dataclass
class Manifest:
    files: dict[str, Artifact] = field(default_factory=dict)
    content: dict[str, bytes] = field(default_factory=dict)
    skipped: Counter[str] = field(default_factory=Counter)
    total: int = 0
    processed: int = 0

    @property
    def checksum(self) -> str:
        rows = [(p, a.oid, a.digest, a.size) for p, a in sorted(self.files.items())]
        return hashlib.sha256(
            json.dumps([rows, self.skipped], sort_keys=True).encode()
        ).hexdigest()


def language(path: str) -> str:
    return LANG.get(PurePosixPath(path).suffix[1:].lower(), "Text")


def verified(reader: Reader, entry: Entry) -> bytes:
    data = reader.blob(entry)
    if git_hash("blob", data) != entry.oid or entry.size not in (None, len(data)):
        raise Failure("invalid_object")
    return data


def rules(lines: list[str]) -> GitIgnoreSpec:
    if len(lines) > 512 or any(
        len(line) > 512 or line.count("*") > 12 for line in lines
    ):
        raise Failure("ignore_limit")
    try:
        return GitIgnoreSpec.from_lines(lines)
    except Exception as exc:
        raise Failure("invalid_ignore") from exc


def build(
    reader: Reader,
    entries: Iterable[Entry],
    settings: Settings,
    reusable: Iterable[Artifact] = (),
    progress: Callable[[int], None] = lambda n: None,
) -> Manifest:
    cache = {item.oid: item for item in reusable}
    result = Manifest()
    entries = sorted(entries, key=lambda entry: entry.path)
    ignores: dict[str, GitIgnoreSpec] = {}
    controls: dict[str, bytes] = {}
    operator = rules(settings.source_excludes)
    # Only regular ignore files participate. Never allow a negation to undo
    # immutable exclusions or a parent directory's exclusion.
    for entry in entries:
        if entry.path.split("/")[-1] != ".gitignore" or path_rule(entry, settings) in {
            "symlink",
            "submodule",
            "special",
            "dependency_or_build",
            "sensitive_path",
        }:
            continue
        data = verified(reader, entry)
        if len(data) > 65536 or len(controls) >= 64:
            raise Failure("ignore_limit")
        controls[entry.path] = data
        ignores[entry.path.removesuffix(".gitignore")] = rules(
            data.decode("utf-8-sig").splitlines()
        )

    def ignored(path: str) -> bool:
        if operator.match_file(path):
            return True
        prefix = ""
        active: list[tuple[str, GitIgnoreSpec]] = []
        parts = path.split("/")
        for pos, part in enumerate(parts):
            if prefix in ignores:
                active.append((prefix, ignores[prefix]))
            prefix += part + ("/" if pos < len(parts) - 1 else "")
            skip = False
            for folder, spec in active:
                match = spec.check_file(prefix[len(folder) :])
                if match.include is not None:
                    skip = match.include
            if skip:
                return True
        return False

    for i, entry in enumerate(entries):
        progress(i)
        path = entry.path
        reason = path_rule(entry, settings)
        if reason or ignored(path):
            result.skipped[reason or "ignored"] += 1
            continue
        item = cache.get(entry.oid)
        if item is None:
            try:
                data = controls[path] if path in controls else verified(reader, entry)
            except Failure as exc:
                if exc.code != "object_limit":
                    raise
                result.skipped["oversize"] += 1
                continue
            reason = (
                "oversize"
                if len(data) > settings.max_file_bytes
                else content_rule(data)
            )
            if reason:
                result.skipped[reason] += 1
                continue
            item = Artifact(entry.oid, hashlib.sha256(data).hexdigest(), len(data))
            result.content[item.digest] = data
            cache[entry.oid] = item
            result.processed += 1
        result.total += item.size
        if result.total > settings.source_bytes:
            raise Failure("source_limit")
        result.files[path] = item
    return result
