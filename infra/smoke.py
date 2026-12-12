"""Local Compose acceptance checks. Only --outage interrupts the broker."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

API = "http://127.0.0.1:" + os.environ.get("RM_API_PORT", "8000")
WEB = "http://127.0.0.1:" + os.environ.get("RM_WEB_PORT", "5173")


def compose(*args: str) -> None:
    subprocess.run(
        [sys.executable, str(Path(__file__).with_name("compose.py")), *args],
        check=True,
        timeout=90,
    )


def check(url: str, expected: int, **fields: object) -> None:
    deadline = monotonic() + 40
    while True:
        try:
            try:
                response = urlopen(url, timeout=8)
            except HTTPError as error:
                response = error
            with response:
                data = json.load(response)
                if response.status == expected and all(
                    data.get(key) == value for key, value in fields.items()
                ):
                    print(f"{url} -> {expected}")
                    return
        except (TimeoutError, URLError, json.JSONDecodeError):
            pass
        if monotonic() >= deadline:
            raise RuntimeError(f"{url} did not reach expected state ({expected})")
        sleep(1)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--outage",
        action="store_true",
        help="Stop and restart this project's Redis service",
    )
    args = parser.parse_args()
    check(API + "/health/live", 200, status="alive")
    check(API + "/health/ready", 200, status="ready")
    check(
        WEB + "/api/v1/status",
        200,
        database=True,
        vector=True,
        schema_current=True,
        redis=True,
    )
    if args.outage:
        try:
            compose("stop", "redis")
            check(API + "/health/ready", 503, code="service_unavailable")
            check(API + "/health/live", 200, status="alive")
            check(WEB + "/api/v1/status", 200, database=True, redis=False)
        finally:
            compose("start", "redis")
        check(API + "/health/ready", 200, status="ready")
        check(WEB + "/api/v1/status", 200, redis=True)
    compose("exec", "-T", "api", "python", "-m", "repomind.probe")


if __name__ == "__main__":
    main()
