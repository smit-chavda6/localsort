"""One-time model download.

This is the ONLY part of LocalSort that uses the internet. It downloads three
model files (GET requests only) and sends nothing about you or your images.
"""

from __future__ import annotations

import json
import shutil
import urllib.request
from pathlib import Path

from .model import (
    MODEL_FILES,
    MODEL_REPO,
    MODEL_REVISION,
    MODEL_SHA256,
    default_model_dir,
    sha256_file,
)


def fetch(url: str, target: Path, progress=None) -> None:
    """Download `url` to `target` (via a .part file). progress(done, total) as it goes."""
    tmp = target.with_suffix(target.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "localsort"})
    with urllib.request.urlopen(req, timeout=60) as resp, open(tmp, "wb") as f:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    tmp.replace(target)


def download_model(model_dir: Path | None = None, log=print, progress=None,
                   faces_dir: Path | None = None, ai_dir: Path | None = None) -> Path:
    """progress(file_name, file_number, file_count, done_bytes, total_bytes), if given."""
    from . import aidetect
    from .faces import FACE_MODELS

    count = len(MODEL_FILES) + len(FACE_MODELS) + 1
    model_dir = Path(model_dir or default_model_dir())
    model_dir.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for name, remote in MODEL_FILES.items():
        target = model_dir / name
        if not target.is_file():
            url = f"https://huggingface.co/{MODEL_REPO}/resolve/{MODEL_REVISION}/{remote}"
            log(f"Downloading {name} ...")
            number = list(MODEL_FILES).index(name) + 1
            fetch(url, target, progress and (
                lambda d, t, name=name, number=number: progress(name, number, count, d, t)))
        digest = sha256_file(target)
        expected = MODEL_SHA256.get(name)
        if expected and digest != expected:
            target.unlink()
            raise RuntimeError(f"Checksum mismatch for {name}; the download was deleted.")
        hashes[name] = digest
    (model_dir / "manifest.json").write_text(
        json.dumps({"repo": MODEL_REPO, "revision": MODEL_REVISION, "sha256": hashes}, indent=2)
    )
    log(f"Model ready in {model_dir}")
    # The model LocalSort used before v0.12 (CLIP B/32) is no longer needed.
    import shutil as _shutil

    old = model_dir.parent / "clip-vit-b32"
    if old.is_dir() and old != model_dir:
        _shutil.rmtree(old, ignore_errors=True)
        log("Removed the previous, less accurate model.")
    # Face models (~40 MB). Downloading them doesn't scan anything: face grouping
    # only runs when you ask for it with `localsort faces`.
    from .faces import download_models

    download_models(faces_dir, log=log, progress=progress and (
        lambda name, i, d, t: progress(name, len(MODEL_FILES) + i, count, d, t)))
    log("Face models ready (used only if you run `localsort faces`).")
    # The AI-picture detector (~180 MB), used only when you ask for a check.
    aidetect.download_model(ai_dir, log=log, progress=progress and (
        lambda name, i, d, t: progress(name, count - 1 + i, count, d, t)))
    log("AI-picture detector ready (used only when you ask).")
    return model_dir
