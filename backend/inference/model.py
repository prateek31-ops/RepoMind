"""Fetch exactly two pinned, verified, non-executable public model artifacts."""

import hashlib
from pathlib import Path
from urllib.request import urlopen

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
ARTIFACTS = {
    "tokenizer.json": (
        466247,
        "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    ),
    "onnx/model_quint8_avx2.onnx": (
        23046789,
        "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
    ),
}


def verify(folder: Path, download: bool = False) -> None:
    for name, (size, sha) in ARTIFACTS.items():
        target = folder / Path(name).name
        if download and not target.exists():
            with urlopen(
                f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{name}", timeout=90
            ) as stream:
                data = stream.read(size + 1)
            if len(data) != size or hashlib.sha256(data).hexdigest() != sha:
                raise ValueError("Model checksum mismatch")
            with target.open("xb") as file:
                file.write(data)
        if (
            target.is_symlink()
            or target.stat().st_size != size
            or hashlib.sha256(target.read_bytes()).hexdigest() != sha
        ):
            raise ValueError("Unverified model")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2] / ".local" / "minilm"
    root.mkdir(parents=True, exist_ok=True)
    verify(root, True)
    print("Verified", MODEL, REVISION, sum(n for n, _ in ARTIFACTS.values()), "bytes")
