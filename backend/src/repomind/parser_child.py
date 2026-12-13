"""Isolated Linux parser entry point. No application settings or database access."""

import base64
import ctypes
import errno
import json
import resource
import signal
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from repomind.syntax import GRAMMARS, Limits, extract, grammar


def restrict() -> None:
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_AS, (120 << 20, 120 << 20))
    for language in GRAMMARS:
        grammar(language)
    # No new descriptors, file opens, networking, exec or subprocesses after startup.
    lib = ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.restype = ctypes.c_void_p
    ctx = ctypes.c_void_p(lib.seccomp_init(0x00050000 | errno.EPERM))
    if not ctx:
        raise RuntimeError
    for name in "read write close fstat newfstatat lseek brk mmap mremap mprotect munmap madvise futex getrandom clock_gettime rt_sigaction rt_sigprocmask rt_sigreturn getpid gettid setitimer exit exit_group".split():
        number = lib.seccomp_syscall_resolve_name(name.encode())
        if number >= 0 and lib.seccomp_rule_add(ctx, 0x7FFF0000, number, 0) != 0:
            raise RuntimeError
    if lib.seccomp_load(ctx) != 0:
        raise RuntimeError
    lib.seccomp_release(ctx)


def main() -> None:
    restrict()
    for raw in sys.stdin.buffer:
        request = json.loads(raw)
        limits = Limits(**request["limits"])
        signal.setitimer(signal.ITIMER_REAL, limits.parse_ms / 1000)
        result = extract(request["lang"], base64.b64decode(request["data"]), limits)
        output = json.dumps(asdict(result), ensure_ascii=False).encode()
        signal.setitimer(signal.ITIMER_REAL, 0)
        sys.stdout.buffer.write(output + b"\n")
        sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
