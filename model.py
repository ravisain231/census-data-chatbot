"""Fetch immutable llama.cpp and Qwen3 artifacts at Docker build time."""

import hashlib
import platform
import shutil
import tarfile
from pathlib import Path
from urllib.request import urlopen


def download(url, dest, digest):
    with urlopen(url, timeout=180) as response, open(dest, "wb") as out:
        shutil.copyfileobj(response, out)
    with open(dest, "rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != digest:
            raise ValueError(f"Checksum mismatch for {dest}")


if __name__ == "__main__":
    arch, checksum = {
        "x86_64": (
            "x64",
            "b706b790b13ab9320bcfe9e1c6ea9c7d0bd67b9f29d6859cb7fa708b3fa6438d",
        ),
        "aarch64": (
            "arm64",
            "17571bc337de55b5fed9cb158ef2a4941b4cd63e9094097d6dc6e392bde15111",
        ),
    }[platform.machine()]
    archive = Path("llama.tar.gz")
    download(
        f"https://github.com/ggml-org/llama.cpp/releases/download/b13810/llama-b13810-bin-ubuntu-{arch}.tar.gz",
        archive,
        checksum,
    )
    with tarfile.open(archive) as tar:
        tar.extractall("unpacked", filter="data")
    next(Path("unpacked").rglob("llama-server")).parent.rename("bin")
    archive.unlink()
    sha = "7f4030143c1c477224c5434f8272c662a8b042079a0a584f0a27a1684fe2e1fa"
    download(
        f"https://registry.ollama.ai/v2/library/qwen3/blobs/sha256:{sha}",
        "qwen.gguf",
        sha,
    )
