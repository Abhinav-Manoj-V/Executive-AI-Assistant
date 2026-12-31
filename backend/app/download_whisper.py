"""Fetch the pinned open-source Whisper Base model for offline inference."""

from hashlib import file_digest
from pathlib import Path
from urllib.request import urlopen

from app.settings import Settings

REPOSITORY = "https://huggingface.co/Systran/faster-whisper-base"
REVISION = "ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66"
MODEL_FILES = {
    "config.json": 2309,
    "tokenizer.json": 2203239,
    "vocabulary.txt": 459861,
    "model.bin": 145217532,
}
WEIGHTS_SHA256 = "d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9"


def matches(path: Path, name: str) -> bool:
    if not path.is_file() or path.stat().st_size != MODEL_FILES[name]:
        return False
    if name != "model.bin":
        return True
    with path.open("rb") as model:
        return file_digest(model, "sha256").hexdigest() == WEIGHTS_SHA256


def download(model_dir: Path) -> None:
    model_dir.mkdir(parents=True, exist_ok=True)
    for name in MODEL_FILES:
        target = model_dir / name
        if matches(target, name):
            continue
        url = f"{REPOSITORY}/resolve/{REVISION}/{name}?download=true"
        temporary = target.with_suffix(target.suffix + ".partial")
        print(f"Downloading Whisper Base {name}", flush=True)
        try:
            with urlopen(url, timeout=60) as response, temporary.open("wb") as destination:
                received = 0
                while block := response.read(1024**2):
                    received += len(block)
                    if received > MODEL_FILES[name]:
                        raise RuntimeError(f"Unexpected model file size for {name}.")
                    destination.write(block)
            if not matches(temporary, name):
                raise RuntimeError(f"Model verification failed for {name}.")
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
    print(f"Whisper Base ready in {model_dir}", flush=True)


if __name__ == "__main__":
    download(Settings().whisper_model_dir)
