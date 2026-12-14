"""Fetch the single pinned data file without loading any repository code."""

import hashlib
import tempfile
from pathlib import Path
from urllib.request import urlopen

REPO = "Qwen/Qwen2.5-Coder-0.5B-Instruct-GGUF"
REVISION = "ebb2015119c907b064c512bf053e945850b5875f"
NAME = "qwen2.5-coder-0.5b-instruct-q4_k_m.gguf"
SHA = "1d9614638d18024d0fbb36575a15f1302a3adf044df10345688ec4f6e1c4ff32"
SIZE = 491400064


def verify(path: Path) -> None:
    with path.open("rb") as f:
        if (
            path.is_symlink()
            or path.stat().st_size != SIZE
            or hashlib.file_digest(f, "sha256").hexdigest() != SHA
        ):
            raise ValueError("Unexpected model file")


def main() -> None:
    folder = Path(__file__).resolve().parents[1] / ".local" / "generator"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / NAME
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            part = Path(temp) / NAME
            with (
                urlopen(
                    f"https://huggingface.co/{REPO}/resolve/{REVISION}/{NAME}",
                    timeout=90,
                ) as src,
                part.open("xb") as out,
            ):
                while chunk := src.read(1 << 20):
                    if out.tell() + len(chunk) > SIZE:
                        raise ValueError("Size limit")
                    out.write(chunk)
            verify(part)
            target.hardlink_to(part)
    verify(target)
    print(REPO, REVISION, SIZE, "verified")


if __name__ == "__main__":
    main()
