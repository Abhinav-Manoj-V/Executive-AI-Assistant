"""Download the official all-MiniLM-L6-v2 ONNX export for offline retrieval."""

from hashlib import file_digest
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

from app.settings import Settings

REPO = "https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
FILES = {
    "tokenizer.json": (466247, "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037"),
    "onnx/model.onnx": (
        90405214,
        "6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452",
    ),
}


def valid(path: Path, size: int, digest: str) -> bool:
    if not path.is_file() or path.stat().st_size != size:
        return False
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest() == digest


def download(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for name, (size, digest) in FILES.items():
        target = root / Path(name).name
        if valid(target, size, digest):
            continue
        print(f"Downloading MiniLM {name}", flush=True)
        temporary = None
        try:
            with NamedTemporaryFile(dir=root, delete=False) as destination:
                temporary = Path(destination.name)
                with urlopen(
                    f"{REPO}/resolve/{REVISION}/{name}?download=true", timeout=60
                ) as response:
                    received = 0
                    while data := response.read(1024**2):
                        received += len(data)
                        if received > size:
                            raise RuntimeError(f"Unexpected size for {name}.")
                        destination.write(data)
            if not valid(temporary, size, digest):
                raise RuntimeError(f"Verification failed for {name}.")
            temporary.replace(target)
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)
    print(f"MiniLM ready in {root}", flush=True)


if __name__ == "__main__":
    download(Settings().embedding_model_dir)
