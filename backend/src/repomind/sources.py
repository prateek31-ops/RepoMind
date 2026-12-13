"""Bounded, checkout-free access to committed Git trees."""

import base64
import hashlib
import http.client
import ipaddress
import json
import re
import socket
import ssl
import time
import unicodedata
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import quote

from repomind.config import Settings
from repomind.repositories import Metadata, github_locator


class Failure(Exception):
    def __init__(self, code: str, transient: bool = False):
        super().__init__(code)
        self.code = code
        self.transient = transient


def branch_name(value: str) -> str:
    if not value or len(value) > 120 or value.strip() != value:
        raise Failure("invalid_ref")
    try:
        Metadata.branch(value)
    except ValueError as exc:
        raise Failure("invalid_ref") from exc
    return value


def oid(value: str) -> str:
    if not re.fullmatch("[0-9a-f]{40}", value):
        raise Failure("invalid_object")
    return value


def git_hash(kind: str, data: bytes) -> str:
    return hashlib.sha1(
        f"{kind} {len(data)}\0".encode() + data, usedforsecurity=False
    ).hexdigest()


@dataclass(frozen=True)
class Entry:
    path: str
    mode: str
    oid: str
    size: int | None = None


class Reader(Protocol):
    def resolve(self, ref: str | None) -> tuple[str, str]: ...
    def entries(self, commit: str) -> Iterator[Entry]: ...
    def blob(self, entry: Entry) -> bytes: ...


class Budget:
    def __init__(
        self, settings: Settings, heartbeat: Callable[[], None] = lambda: None
    ):
        self.settings = settings
        self.heartbeat = heartbeat
        self.remaining = settings.acquisition_bytes
        self.deadline = time.monotonic() + settings.ingestion_seconds
        self.paths: set[str] = set()
        self.requests = 0

    def charge(self, count: int = 0) -> None:
        self.remaining -= count
        if self.remaining < 0:
            raise Failure("acquisition_limit")
        if time.monotonic() > self.deadline:
            raise Failure("timeout", True)
        self.heartbeat()

    def path(self, path: str) -> None:
        self.charge()
        parts = path.split("/")
        if len(parts) > self.settings.max_depth or len(path.encode()) > 1024:
            raise Failure("path_limit")
        if (
            not path.isprintable()
            or "\\" in path
            or ":" in path
            or any(p in {"", ".", ".."} or p.endswith((".", " ")) for p in parts)
        ):
            raise Failure("unsafe_path")
        key = unicodedata.normalize("NFC", path).casefold()
        if key in self.paths:
            raise Failure("ambiguous_path")
        self.paths.add(key)
        if len(self.paths) > self.settings.max_entries:
            raise Failure("entry_limit")


HOST = "api.github.com"


class PublicHTTPS(http.client.HTTPSConnection):
    """Pin the validated address while retaining TLS certificate and host checks."""

    def connect(self) -> None:
        addresses = socket.getaddrinfo(HOST, 443, socket.AF_INET, socket.SOCK_STREAM)
        if not addresses or any(
            not ipaddress.ip_address(addr[4][0]).is_global for addr in addresses
        ):
            raise Failure("unsafe_destination")
        raw = socket.create_connection((str(addresses[0][4][0]), 443), self.timeout)
        self.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=HOST)


class GitHub:
    def __init__(self, locator: str, budget: Budget):
        if github_locator("https://github.com/" + locator) != locator:
            raise Failure("invalid_source")
        self.root = "/repos/" + locator
        self.budget = budget

    def get(self, suffix: str, missing: str, cap: int = 2 << 20) -> dict[str, Any]:
        budget = self.budget
        budget.charge()
        budget.requests += 1
        if budget.requests > budget.settings.github_requests:
            raise Failure("request_limit")
        conn = PublicHTTPS(HOST, timeout=budget.settings.network_seconds)
        try:
            conn.request(
                "GET",
                self.root + suffix,
                headers={
                    "User-Agent": "RepoMind/0.3",
                    "Accept": "application/vnd.github+json",
                },
            )
            with conn.getresponse() as response:
                if response.status == 429 or (
                    response.status == 403
                    and (
                        response.getheader("X-RateLimit-Remaining") == "0"
                        or response.getheader("Retry-After")
                    )
                ):
                    raise Failure("rate_limited", True)
                if 300 <= response.status < 400:
                    raise Failure("redirect_refused")
                if response.status >= 500:
                    raise Failure("provider_unavailable", True)
                if response.status in {404, 409, 422}:
                    raise Failure(missing)
                if response.status != 200:
                    raise Failure("provider_denied")
                body = bytearray()
                while chunk := response.read(65536):
                    budget.charge(len(chunk))
                    if len(body) + len(chunk) > cap:
                        raise Failure("response_limit")
                    body.extend(chunk)
            result = json.loads(body)
            if not isinstance(result, dict):
                raise Failure("provider_response")
            return result
        except TimeoutError as exc:
            raise Failure("timeout", True) from exc
        except (OSError, http.client.HTTPException) as exc:
            raise Failure("network", True) from exc
        finally:
            conn.close()

    def verify(self) -> str:
        info = self.get("", "repository_unavailable")
        if (
            info.get("private") is not False
            or info.get("visibility") != "public"
            or "/repos/" + info["full_name"].lower() != self.root
        ):
            raise Failure("repository_unavailable")
        return branch_name(info["default_branch"])

    def resolve(self, ref: str | None) -> tuple[str, str]:
        default = self.verify()
        name = branch_name(ref or default)
        result = self.get("/branches/" + quote(name, safe=""), "ref_missing")
        if result["name"] != name:
            raise Failure("ref_missing")
        return name, oid(result["commit"]["sha"])

    def entries(self, commit: str) -> Iterator[Entry]:
        info = self.get("/git/commits/" + oid(commit), "commit_missing")
        if info["sha"] != commit:
            raise Failure("invalid_object")
        yield from self.walk(oid(info["tree"]["sha"]), "", True)

    def walk(self, tree: str, prefix: str, recursive: bool) -> Iterator[Entry]:
        result = self.get(
            "/git/trees/" + tree + ("?recursive=1" if recursive else ""),
            "commit_missing",
            4 << 20,
        )
        if result["truncated"]:
            if not recursive:
                raise Failure("tree_truncated")
            yield from self.walk(tree, prefix, False)
            return
        if result["sha"] != tree:
            raise Failure("invalid_object")
        for item in result["tree"]:
            path = prefix + item["path"]
            self.budget.path(path)
            obj = oid(item["sha"])
            if item["type"] == "tree":
                if not recursive:
                    yield from self.walk(obj, path + "/", False)
            else:
                yield Entry(path, item["mode"], obj, item.get("size"))

    def blob(self, entry: Entry) -> bytes:
        info = self.get("/git/blobs/" + oid(entry.oid), "blob_missing")
        if info["encoding"] != "base64":
            raise Failure("provider_response")
        return base64.b64decode(info["content"].replace("\n", ""), validate=True)
