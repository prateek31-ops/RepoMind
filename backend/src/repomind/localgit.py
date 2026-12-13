"""Read a single operator-mounted Git metadata directory. No config, helpers or checkout."""

import os
import re
import stat
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

from repomind.sources import Budget, Entry, Failure, branch_name, git_hash, oid

_DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


@contextmanager
def directory(root: Path, parts: list[str]) -> Iterator[int]:
    fd = os.open(root, _DIR)
    try:
        for part in parts:
            if not part or part in {".", ".."} or "/" in part:
                raise Failure("unsafe_path")
            child = os.open(part, _DIR, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def inflate(stream: BinaryIO, cap: int, budget: Budget) -> bytes:
    decoder = zlib.decompressobj()
    out = bytearray()
    while not decoder.eof:
        chunk = stream.read(8192)
        if not chunk:
            raise Failure("invalid_object")
        piece = decoder.decompress(chunk, cap - len(out) + 1)
        budget.charge(max(len(piece), len(chunk) - len(decoder.unused_data)))
        out.extend(piece)
        if len(out) > cap:
            raise Failure("object_limit")
    return bytes(out)


def apply_delta(base: bytes, delta: bytes, limit: int) -> bytes:
    it = iter(delta)

    def length() -> int:
        value = 0
        for shift in range(0, 35, 7):
            byte = next(it)
            value |= (byte & 127) << shift
            if byte < 128:
                return value
        raise Failure("invalid_delta")

    if length() != len(base):
        raise Failure("invalid_delta")
    size = length()
    if size > limit:
        raise Failure("object_limit")
    result = bytearray()
    for command in it:
        if command & 128:
            start = 0
            count = 0
            for i in range(4):
                if command & (1 << i):
                    start |= next(it) << (8 * i)
            for i in range(3):
                if command & (16 << i):
                    count |= next(it) << (8 * i)
            count = count or 65536
            if start + count > len(base):
                raise Failure("invalid_delta")
            result.extend(base[start : start + count])
        elif command:
            for _ in range(command):
                result.append(next(it))
        else:
            raise Failure("invalid_delta")
        if len(result) > size:
            raise Failure("invalid_delta")
    if len(result) != size:
        raise Failure("invalid_delta")
    return bytes(result)


class LocalGit:
    def __init__(self, root: Path, source: str, budget: Budget):
        if not re.fullmatch("[A-Za-z0-9_-]{1,64}", source):
            raise Failure("invalid_source")
        self.root = root
        self.source = source
        self.budget = budget
        self.index: dict[str, tuple[str, int]] | None = None

    def open(self, path: str) -> BinaryIO:
        *parents, name = path.split("/")
        with directory(self.root, [self.source, *parents]) as parent:
            fd = os.open(
                name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent
            )
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                os.close(fd)
                raise Failure("unsafe_source")
            return os.fdopen(fd, "rb")

    def read(self, path: str, limit: int) -> bytes:
        with self.open(path) as f:
            data = f.read(limit + 1)
        self.budget.charge(len(data))
        if len(data) > limit:
            raise Failure("object_limit")
        return data

    def resolve(self, ref: str | None) -> tuple[str, str]:
        try:
            self.read("objects/info/alternates", 4096)
        except FileNotFoundError:
            pass
        else:
            raise Failure("unsafe_source")
        if not ref:
            head = self.read("HEAD", 256).decode("ascii").rstrip("\r\n")
            if not head.startswith("ref: refs/heads/"):
                raise Failure("default_branch_missing")
            ref = head.removeprefix("ref: refs/heads/")
        name = branch_name(ref)
        path = "refs/heads/" + name
        try:
            return name, oid(self.read(path, 64).decode("ascii").strip())
        except FileNotFoundError:
            try:
                for line in self.read("packed-refs", 1 << 20).splitlines():
                    key, _, value = line.partition(b" ")
                    if value == path.encode():
                        return name, oid(key.decode("ascii"))
            except FileNotFoundError:
                pass
            raise Failure("ref_missing") from None

    def pack_index(self) -> dict[str, tuple[str, int]]:
        result: dict[str, tuple[str, int]] = {}
        with (
            directory(self.root, [self.source, "objects", "pack"]) as fd,
            os.scandir(fd) as files,
        ):
            for no, entry in enumerate(files):
                if no >= 128:
                    raise Failure("pack_limit")
                if not re.fullmatch(r"pack-[a-f0-9]{40}\.idx", entry.name):
                    continue
                path = "objects/pack/" + entry.name
                idx = self.read(path, 2 << 20)
                if idx[:8] != b"\xfftOc\0\0\0\2":
                    raise Failure("unsupported_pack")
                count = int.from_bytes(idx[1028:1032])
                if count + len(result) > 50000 or len(idx) < 1072 + 28 * count:
                    raise Failure("pack_limit")
                for pos in range(count):
                    offset = 1032 + 24 * count + 4 * pos
                    start = int.from_bytes(idx[offset : offset + 4])
                    if start >= 1 << 31:
                        raise Failure("pack_limit")
                    key = idx[1032 + 20 * pos : 1052 + 20 * pos].hex()
                    result[key] = (path[:-3] + "pack", start)
        return result

    def packed(self, path: str, offset: int, depth: int) -> tuple[str, bytes]:
        if depth > 32 or offset < 12:
            raise Failure("pack_limit")
        with self.open(path) as f:
            if f.read(8) not in {b"PACK\0\0\0\2", b"PACK\0\0\0\3"}:
                raise Failure("unsupported_pack")
            f.seek(offset)
            byte = f.read(1)[0]
            code = (byte >> 4) & 7
            size = byte & 15
            shift = 4
            while byte & 128:
                byte = f.read(1)[0]
                size |= (byte & 127) << shift
                shift += 7
                if shift > 39:
                    raise Failure("invalid_object")
            parent = 0
            ref = ""
            if code == 6:
                byte = f.read(1)[0]
                distance = byte & 127
                while byte & 128:
                    byte = f.read(1)[0]
                    distance = ((distance + 1) << 7) + (byte & 127)
                    if distance > offset:
                        raise Failure("invalid_delta")
                parent = offset - distance
            if code == 7:
                ref = f.read(20).hex()
            if size > 2 << 20:
                raise Failure("object_limit")
            data = inflate(f, size, self.budget)
            if len(data) != size:
                raise Failure("invalid_object")
        if code in (1, 2, 3):
            return ("", "commit", "tree", "blob")[code], data
        if code not in (6, 7):
            raise Failure("invalid_delta")
        base_kind, base = (
            self.object(ref, depth + 1) if ref else self.packed(path, parent, depth + 1)
        )
        expanded = apply_delta(base, data, 2 << 20)
        self.budget.charge(len(expanded))
        return base_kind, expanded

    def object(self, key: str, depth: int = 0) -> tuple[str, bytes]:
        oid(key)
        try:
            with self.open("objects/" + key[:2] + "/" + key[2:]) as stream:
                raw = inflate(stream, (2 << 20) + 64, self.budget)
            header, _, data = raw.partition(b"\0")
            kind = header.split(b" ")[0].decode("ascii")
            if header != f"{kind} {len(data)}".encode():
                raise Failure("invalid_object")
        except FileNotFoundError:
            if self.index is None:
                self.index = self.pack_index()
            if key not in self.index:
                raise Failure("object_missing") from None
            kind, data = self.packed(*self.index[key], depth)
        if git_hash(kind, data) != key:
            raise Failure("invalid_object")
        return kind, data

    def expect(self, key: str, kind: str) -> bytes:
        actual, data = self.object(key)
        if actual != kind:
            raise Failure("invalid_object")
        return data

    def entries(self, commit: str) -> Iterator[Entry]:
        header = self.expect(commit, "commit").split(b"\n", 1)[0]
        if not header.startswith(b"tree "):
            raise Failure("invalid_object")
        yield from self.walk(header[5:].decode("ascii"), "")

    def walk(self, key: str, prefix: str) -> Iterator[Entry]:
        data = self.expect(key, "tree")
        pos = 0
        while pos < len(data):
            end = data.index(b"\0", pos)
            mode, name = data[pos:end].split(b" ", 1)
            if b"/" in name:
                raise Failure("unsafe_path")
            path = prefix + name.decode("utf-8")
            self.budget.path(path)
            obj = oid(data[end + 1 : end + 21].hex())
            pos = end + 21
            if mode == b"40000":
                yield from self.walk(obj, path + "/")
            else:
                yield Entry(path, mode.decode("ascii"), obj)

    def blob(self, entry: Entry) -> bytes:
        return self.expect(entry.oid, "blob")
