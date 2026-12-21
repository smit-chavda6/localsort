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


def download_model(model_dir: Path | None = None, log=print) -> Path:
    model_dir = Path(model_dir or default_model_dir())
    model_dir.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for name, remote in MODEL_FILES.items():
        target = model_dir / name
        if not target.is_file():
            url = f"https://huggingface.co/{MODEL_REPO}/resolve/{MODEL_REVISION}/{remote}"
            log(f"Downloading {name} ...")
            tmp = target.with_suffix(target.suffix + ".part")
            req = urllib.request.Request(url, headers={"User-Agent": "localsort"})
            with urllib.request.urlopen(req, timeout=60) as resp, open(tmp, "wb") as f:
                shutil.copyfileobj(resp, f, 1 << 20)
            tmp.replace(target)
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

    download_models(log=log)
    log("Face models ready (used only if you run `localsort faces`).")
    return model_dir
