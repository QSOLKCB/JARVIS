"""Acquire only explicitly listed, digest-verified public assets."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
manifest = json.loads((ROOT / "models/manifest.json").read_text())
runtime = ROOT / ".runtime"

def acquire(path, url, digest):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and hashlib.file_digest(path.open("rb"), "sha256").hexdigest() == digest:
        return
    tmp = path.with_suffix(path.suffix + ".part")
    try:
        subprocess.run(["curl", "--fail", "--location", "--retry", "2",
                        "--max-time", "900", "--output", str(tmp), url], check=True)
        with tmp.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise RuntimeError(f"Asset digest mismatch: {path.name}")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)

w = manifest["whisper"]
acquire(runtime / w["file"], w["url"], w["sha256"])
k = manifest["kokoro"]
for file, digest in k["files"].items():
    acquire(runtime / "kokoro" / file,
            "https://huggingface.co/hexgrad/Kokoro-82M/resolve/" + k["revision"] + "/" + file,
            digest)
