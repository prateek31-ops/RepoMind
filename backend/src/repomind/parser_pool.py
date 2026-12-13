"""One private parser subprocess per analysis. Pipe bytes are never logged."""

import base64
import json
import signal
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

from repomind.sources import Failure
from repomind.syntax import Extraction, Limits


class ParserProcess:
    def __init__(self, limits: Limits):
        self.limits = limits
        self.proc: subprocess.Popen[bytes] | None = None

    def __enter__(self) -> "ParserProcess":
        return self

    def __exit__(self, *args: object) -> None:
        if self.proc:
            self.proc.kill()
            self.proc.wait(timeout=3)
            if self.proc.stdin:
                self.proc.stdin.close()
            if self.proc.stdout:
                self.proc.stdout.close()

    def run(self, lang: str, data: bytes) -> Extraction:
        if self.proc is None:
            self.proc = subprocess.Popen(
                [
                    sys.executable,
                    "-I",
                    "-B",
                    str(Path(__file__).with_name("parser_child.py")),
                ],
                cwd="/",
                env={},
                close_fds=True,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        proc = self.proc
        assert proc.stdin and proc.stdout
        request = json.dumps(
            {
                "lang": lang,
                "data": base64.b64encode(data).decode(),
                "limits": asdict(self.limits),
            }
        )
        try:
            proc.stdin.write(request.encode() + b"\n")
            proc.stdin.flush()
            line = proc.stdout.readline(4 << 20)
        except BrokenPipeError as exc:
            raise Failure("parser_exit") from exc
        if not line:
            raise Failure(
                "parse_timeout"
                if proc.wait(timeout=2) == -signal.SIGALRM
                else "parser_exit"
            )
        if not line.endswith(b"\n"):
            raise Failure("artifact_limit")
        return Extraction(**json.loads(line))
