"""Run the pinned local model on loopback. Windows x64 installer and launcher."""
from pathlib import Path
import argparse
import hashlib
import subprocess
import zipfile
import time

import requests

ROOT = Path(__file__).resolve().parents[1] / ".local-llm"
EXE = ROOT / "llama-server.exe"
MODEL = ROOT / "model.gguf"
SERVER = "https://github.com/ggml-org/llama.cpp/releases/download/b13171/llama-b13171-bin-win-cpu-x64.zip"
WEIGHTS = "https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/resolve/main/Qwen3-0.6B-Q8_0.gguf"


def download(url, path, digest):
    if path.exists() and checksum(path) == digest:
        return
    temp = path.with_suffix(".part")
    print("Downloading", path.name, flush=True)
    with requests.get(url, stream=True, timeout=120) as response:
        response.raise_for_status()
        with temp.open("wb") as f:
            for block in response.iter_content(1024 * 1024):
                f.write(block)
    if checksum(temp) != digest:
        raise RuntimeError(f"Checksum mismatch for {path.name}")
    temp.replace(path)


def checksum(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def install():
    ROOT.mkdir(exist_ok=True)
    archive = ROOT / "llama.zip"
    download(SERVER, archive, "5d91f747a77f5418ba825ec7f6b7a51c31fdbada720a51ad6ba3c3982525fbef")
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(ROOT)
    download(WEIGHTS, MODEL, "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031")


def start():
    from scout.local import ready
    if ready():
        return
    if not EXE.exists() or not MODEL.exists():
        raise SystemExit("Run python -m scripts.local_server --install first.")
    with (ROOT / "server.log").open("w") as log:
        proc = subprocess.Popen([str(EXE), "-m", str(MODEL), "--alias", "qwen3",
                                 "--host", "127.0.0.1", "--port", "18417", "-c", "8192",
                                 "-np", "1", "-t", "4", "--jinja", "--reasoning", "off", "--no-webui"],
                                creationflags=subprocess.CREATE_NO_WINDOW, stdout=log, stderr=log)
    for _ in range(60):
        if ready():
            print("Qwen is ready on port 18417.")
            return
        if proc.poll() is not None:
            break
        time.sleep(1)
    raise SystemExit("Could not start Qwen. Check .local-llm/server.log.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--install", action="store_true")
    if parser.parse_args().install:
        install()
    start()
