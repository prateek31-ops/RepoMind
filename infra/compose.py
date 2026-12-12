"""Use one local secret file outside the checkout and synced Desktop."""

import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parent = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".config")))
    folder = parent / "RepoMind"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    config = folder / "foundation.env"
    if not config.exists():
        with open(
            config, "x", opener=lambda path, flags: os.open(path, flags, 0o600)
        ) as f:
            for role in ("ADMIN", "MIGRATION", "APP", "REDIS"):
                f.write(f"RM_{role}_PASSWORD={secrets.token_hex(32)}\n")
    docker = shutil.which("docker")
    if not docker and os.name == "nt":
        binary = parent / "Programs/DockerDesktop/resources/bin"
        os.environ["PATH"] = str(binary) + os.pathsep + os.environ["PATH"]
        docker = shutil.which("docker")
    if not docker:
        raise SystemExit("Docker CLI unavailable")
    return subprocess.call(
        [docker, "compose", "--env-file", str(config), *sys.argv[1:]], cwd=ROOT
    )


if __name__ == "__main__":
    sys.exit(main())
