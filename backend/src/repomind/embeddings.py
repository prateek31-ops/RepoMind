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
    if len(batch.rows) != count or batch.calls < 1:
        raise Failure("model_response")
    for row in batch.rows:
        values = row.get("value")
        if (
            not isinstance(values, list)
            or len(values) != DIM
            or any(type(v) not in (float, int) or not math.isfinite(v) for v in values)
            or not math.isclose(sum(v * v for v in values), 1, abs_tol=1e-4)
            or not 1 <= row.get("windows", 0) <= 64
            or row.get("tokens", -1) < 0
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
            obj = json.loads(res.read(1 << 20))
            if not isinstance(obj, dict) or obj.get("revision") != self.revision:
                raise Failure("model_revision")
            return obj
        except (OSError, HTTPException, ValueError) as err:
            raise Failure("model_unavailable") from err
        finally:
            conn.close()

    def encode(self, inputs: list[str], limit: int) -> Batch:
        check_inputs(inputs)
        data = self.request(
            json.dumps({"inputs": inputs, "limit": limit}, ensure_ascii=False).encode()
        )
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
