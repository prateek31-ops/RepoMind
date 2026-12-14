"""Bounded local embedding transport and immutable preprocessing contract."""

import json
import math
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException
from typing import Any, Protocol

from repomind.analysis import fingerprint
from repomind.screening import sensitive
from repomind.sources import Failure

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
DIM = 384


@dataclass(frozen=True)
class Batch:
    rows: list[dict[str, Any]]
    calls: int


class Provider(Protocol):
    revision: str

    def encode(self, inputs: list[str], limit: int) -> Batch: ...


def check_inputs(inputs: list[str]) -> None:
    if (
        not inputs
        or len(inputs) > 32
        or any(
            not t or len(t.encode()) > 16384 or sensitive(t.encode()) for t in inputs
        )
    ):
        raise Failure("input_rejected")


def checked(batch: Batch, count: int) -> Batch:
    if (
        not isinstance(batch.rows, list)
        or len(batch.rows) != count
        or type(batch.calls) is not int
        or not 1 <= batch.calls <= count * 64
    ):
        raise Failure("model_response")
    for row in batch.rows:
        if not isinstance(row, dict):
            raise Failure("model_response")
        values = row.get("value")
        windows = row.get("windows")
        tokens = row.get("tokens")
        if (
            not isinstance(values, list)
            or len(values) != DIM
            or any(type(v) not in (float, int) or not -1 <= v <= 1 for v in values)
            or not math.isclose(sum(v * v for v in values), 1, abs_tol=1e-4)
            or type(windows) is not int
            or not 1 <= windows <= 64
            or type(tokens) is not int
            or not 0 <= tokens <= windows * 254
        ):
            raise Failure("model_response")
    return batch


class Local:
    revision = REVISION

    def __init__(self, timeout: int):
        self.timeout = timeout

    def request(self, body: bytes | None = None) -> dict[str, Any]:
        conn = HTTPConnection("inference", 8090, timeout=self.timeout)
        try:
            conn.request(
                "GET" if body is None else "POST",
                "/status" if body is None else "/encode",
                body,
            )
            res = conn.getresponse()
            if res.status != 200:
                raise Failure(
                    "input_limit" if res.status == 422 else "model_unavailable"
                )
            raw = res.read((1 << 20) + 1)
            if len(raw) > 1 << 20:
                raise Failure("model_response")
            obj = json.loads(raw)
            if not isinstance(obj, dict) or obj.get("revision") != self.revision:
                raise Failure("model_revision")
            if body is None:
                load = obj.get("load_ms", -1)
                if (
                    obj.get("model") != MODEL
                    or type(load) not in (float, int)
                    or not 0 <= load < math.inf
                ):
                    raise Failure("model_response")
            return obj
        except (OSError, HTTPException, ValueError, RecursionError) as err:
            raise Failure("model_unavailable") from err
        finally:
            conn.close()

    def encode(self, inputs: list[str], limit: int) -> Batch:
        check_inputs(inputs)
        data = self.request(
            json.dumps({"inputs": inputs, "limit": limit}, ensure_ascii=False).encode()
        )
        if "rows" not in data or "calls" not in data:
            raise Failure("model_response")
        return checked(Batch(data["rows"], data["calls"]), len(inputs))


def configuration(kind: str, limit: int, revision: str = REVISION) -> dict[str, Any]:
    return dict(
        provider="local" if revision == REVISION else "test",
        model=MODEL,
        revision=revision,
        dimensions=DIM,
        weights="quint8_avx2",
        tokenizer="be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
        runtime="onnxruntime-1.32.0",
        pool="masked-mean-l2-v1",
        limit=limit,
        preprocessing=kind,
        version=1,
        metric="cosine",
    )


def assemble(
    kind: str, source: str, path: str, language: str, name: str | None, doc: str | None
) -> str:
    if kind == "source":
        return source
    return "\n".join(p for p in (language, path, name, (doc or "")[:256], source) if p)


def key(profile: str, value: str) -> str:
    return fingerprint([profile, value])
