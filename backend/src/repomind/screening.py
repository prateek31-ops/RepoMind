"""Shared heuristic screening for untrusted repository metadata and source."""

import base64
import re

SECRET = re.compile(rb"""(?ix)
-----BEGIN[ A-Z0-9_-]{0,48}PRIVATE[ ]KEY-----|rm_[a-z0-9_-]{43}|
(?:AKIA|ASIA)[A-Z0-9]{16}|gh[pousr]_[a-z0-9_]{16,}|github_pat_[a-z0-9_]{16,}|
sk-(?:proj-)?[a-z0-9_-]{16,}|xox[baprs]-[a-z0-9-]{12,}|AIza[a-z0-9_-]{30,}|
[a-z]{2,12}://[^\s/@:]{1,128}:[^\s/@]{1,256}@|
(?:password|passwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|authorization)["']?\s{0,12}[:=]\s{0,12}["']?[^\s"',;]{4,}|
bearer\s+[a-z0-9._-]{12,}|eyJ[a-z0-9_-]{8,}\.[a-z0-9_-]{5,}\.[a-z0-9_-]{6,}""")


def sensitive(data: bytes) -> bool:
    if SECRET.search(data):
        return True
    for match in re.finditer(rb"[A-Za-z0-9+/]{32,}={0,2}", data):
        try:
            if SECRET.search(base64.b64decode(match[0], validate=True)):
                return True
        except ValueError:
            continue
    return False
