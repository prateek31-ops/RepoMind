"""Private bounded CPU encoder. Never log text, headers, or request bodies."""

import json
import os
import resource
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore, Lock
from time import monotonic
from typing import Any

from model import MODEL, REVISION, verify

START = monotonic()


class Encoder:
    def __init__(self) -> None:
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        verify(Path("/model"))
        self.np = np
        self.tokenizer = Tokenizer.from_file("/model/tokenizer.json")
        self.tokenizer.no_padding()
        self.tokenizer.no_truncation()
        options = ort.SessionOptions()
        options.log_severity_level = 4
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.enable_cpu_mem_arena = False
        options.enable_mem_pattern = False
        self.session = ort.InferenceSession(
            "/model/model_quint8_avx2.onnx",
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )
        self.lock = Lock()
        self.calls = 0
        self.documents = 0
        self.runtime = ort.__version__
        self.load_ms = round((monotonic() - START) * 1000, 3)

    def encode(self, texts: list[str], limit: int) -> tuple[list[dict[str, Any]], int]:
        if (
            not 1 <= len(texts) <= 32
            or not 32 <= limit <= 256
            or any(
                not isinstance(t, str) or not t or len(t.encode()) > 16384
                for t in texts
            )
        ):
            raise ValueError
        np = self.np
        results = []
        calls = 0
        # Dynamic int8 activation scales depend on the batch. Only stack windows
        # from one document, so a cache hit cannot perturb a sibling vector.
        for encoded in self.tokenizer.encode_batch(texts, add_special_tokens=False):
            tokens = encoded.ids
            windows = [
                [101, *tokens[i : i + limit - 2], 102]
                for i in range(0, len(tokens), limit - 2)
            ] or [[101, 102]]
            if len(windows) > 64:
                raise ValueError
            pooled = np.zeros(384, dtype=np.float64)
            for start in range(0, len(windows), 4):
                group = windows[start : start + 4]
                width = max(map(len, group))
                ids = np.zeros((len(group), width), dtype=np.int64)
                mask = np.zeros_like(ids)
                for i, seq in enumerate(group):
                    ids[i, : len(seq)] = seq
                    mask[i, : len(seq)] = 1
                hidden = self.session.run(
                    None,
                    {
                        "input_ids": ids,
                        "attention_mask": mask,
                        "token_type_ids": np.zeros_like(ids),
                    },
                )[0]
                calls += 1
                pooled += (hidden * mask[:, :, None]).sum(axis=(0, 1))
            norm = float(np.linalg.norm(pooled))
            if not np.isfinite(norm) or not norm:
                raise ValueError
            results.append(
                dict(
                    value=(pooled / norm).astype("float32").tolist(),
                    tokens=len(tokens),
                    windows=len(windows),
                )
            )
        with self.lock:
            self.documents += len(results)
            self.calls += calls
        return results, calls


try:
    encoder: Encoder | None = Encoder()
except Exception:
    encoder = None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass

    def reply(self, data: dict[str, Any], code: int = 200) -> None:
        body = json.dumps(data, allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path != "/status" or not encoder:
            self.reply({}, 503)
            return
        self.reply(
            dict(
                model=MODEL,
                revision=REVISION,
                runtime=encoder.runtime,
                load_ms=encoder.load_ms,
                documents=encoder.documents,
                calls=encoder.calls,
                peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            )
        )

    def do_POST(self) -> None:
        if self.path != "/encode" or not encoder:
            self.reply({}, 503)
            return
        try:
            n = int(self.headers["Content-Length"])
            if not 0 < n <= 600000:
                raise ValueError
            data = json.loads(self.rfile.read(n))
            rows, calls = encoder.encode(data["inputs"], data["limit"])
            self.reply(dict(revision=REVISION, rows=rows, calls=calls))
        except Exception:
            self.reply({}, 422)


class LocalServer(ThreadingHTTPServer):
    # Bound active requests before starting threads. The same CPU session
    # handles all requests, regardless of the number of clients.
    slots = BoundedSemaphore(
        max(1, min(2, int(os.getenv("RM_INFERENCE_CONCURRENCY", "1"))))
    )
    request_queue_size = 5

    def process_request(self, request: Any, client_address: Any) -> None:
        self.slots.acquire()
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def finish_request(self, request: Any, client_address: Any) -> None:
        request.settimeout(12)
        super().finish_request(request, client_address)

    def handle_error(self, request: Any, client_address: Any) -> None:
        pass


if __name__ == "__main__":
    LocalServer(("0.0.0.0", 8090), Handler).serve_forever()
