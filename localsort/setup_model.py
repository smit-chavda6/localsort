"""Downloading the AI models, each of them once.

This is the ONLY part of LocalSort that uses the internet. It downloads the
model files (GET requests only) and sends nothing about you or your images.

The installed app already has the model that sorts your photos. Two parts that
not everyone uses, grouping faces and the AI-picture check, are downloaded when
you ask for them, and never otherwise.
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


PARTS = ("model", "faces", "ai")


def _trusted():
    """Certificates to check the server with. The Linux app can't rely on finding the
    system's, which every distribution keeps somewhere else."""
    import ssl

    context = ssl.create_default_context()
    try:
        import certifi

        context.load_verify_locations(certifi.where())
    except (ImportError, OSError):
        pass  # the system's own are used
    return context


def fetch(url: str, target: Path, progress=None) -> None:
    """Download `url` to `target` (via a .part file). progress(done, total) as it goes."""
    tmp = target.with_suffix(target.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "localsort"})
    with urllib.request.urlopen(req, timeout=60, context=_trusted()) as resp, open(tmp, "wb") as f:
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
                   faces_dir: Path | None = None, ai_dir: Path | None = None,
                   parts: tuple[str, ...] = PARTS) -> Path:
    """progress(file_name, file_number, file_count, done_bytes, total_bytes), if given."""
    from . import aidetect
    from .faces import FACE_MODELS, download_models

    model_dir = Path(model_dir or default_model_dir())
    count = (("model" in parts) * len(MODEL_FILES) + ("faces" in parts) * len(FACE_MODELS) + ("ai" in parts))
    before = 0

    def step(name, i, done, total):
        progress(name, before + i, count, done, total)

    told = step if progress else None
    if "model" in parts:
        _download_sorter(model_dir, log, told)
        before += len(MODEL_FILES)
    if "faces" in parts:
        # ~40 MB. Downloading them doesn't scan anything: face grouping only runs
        # when you ask for it.
        download_models(faces_dir, log=log, progress=told)
        before += len(FACE_MODELS)
        log("Face models ready (used only if you group faces).")
    if "ai" in parts:
        aidetect.download_model(ai_dir, log=log, progress=told)  # ~180 MB
        log("AI-picture detector ready (used only when you ask).")
    return model_dir


def _download_sorter(model_dir: Path, log, progress) -> None:
    model_dir.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for number, (name, remote) in enumerate(MODEL_FILES.items(), 1):
        target = model_dir / name
        if not target.is_file():
            url = f"https://huggingface.co/{MODEL_REPO}/resolve/{MODEL_REVISION}/{remote}"
            log(f"Downloading {name} ...")
            fetch(url, target, progress and (
                lambda d, t, name=name, number=number: progress(name, number, d, t)))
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
    old = model_dir.parent / "clip-vit-b32"
    if old.is_dir() and old != model_dir:
        shutil.rmtree(old, ignore_errors=True)
        log("Removed the previous, less accurate model.")
