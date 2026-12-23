"""Was this picture made with AI? A careful guess, worked out on this computer.

Two kinds of evidence, strongest first:
1. What the file itself says (aimarks.py).
2. A detector that looks at the picture: Smaug-AI-Image-Detector by Abacus.AI, in
   a smaller 4-bit build that runs on an ordinary processor (Apache-2.0).

No detector is reliable enough to be proof. It misses some AI pictures, and once
in a while calls a real photo AI, so answers are worded as likelihoods and nothing
is ever moved or deleted because of one."""

import io
import json
import threading
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from . import aimarks

AI_MODEL_FILE = "smaug-ai-image-detector.onnx"
AI_MODEL = {
    "repo": "21amd21/smaug-ai-image-detector-web",
    "revision": "1f7d2da952f86543c6c878450ee8fc82750bd14d",
    "file": "model.onnx",
    "sha256": "982222b91a85102fc7fadfce488c182afd9556f7166343f51606670724b951e6",
}
AI_MODEL_TAG = "smaug-web@1f7d2da"  # stored with each answer, so a better detector asks again
LIKELY = 0.5
MAYBE = 0.2
CROP = 528
MAX_BYTES = 100_000_000  # for a picture dropped on the screen
SMALLEST = 200  # shorter side; below this there's too little to look at

_lock = threading.Lock()
_shared: "Detector | None" = None


def ai_model_path() -> Path:
    from .model import part_home

    return part_home("ai-check", AI_MODEL_FILE) / AI_MODEL_FILE


def model_installed() -> bool:
    return ai_model_path().is_file()


def download_model(folder: Path | None = None, log=print, progress=None) -> None:
    """progress(file_name, file_number, done_bytes, total_bytes), if given."""
    from .model import sha256_file
    from .setup_model import fetch

    target = Path(folder) / AI_MODEL_FILE if folder else ai_model_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.is_file():
        log(f"Downloading {AI_MODEL_FILE} ...")
        fetch(f"https://huggingface.co/{AI_MODEL['repo']}/resolve/{AI_MODEL['revision']}/{AI_MODEL['file']}",
              target, progress and (lambda d, t: progress(AI_MODEL_FILE, 1, d, t)))
    if sha256_file(target) != AI_MODEL["sha256"]:
        target.unlink()
        raise RuntimeError(f"Checksum mismatch for {AI_MODEL_FILE}; the download was deleted.")


def crops(img: Image.Image) -> np.ndarray:
    """Three squares along the picture, as the detector was made to see it."""
    img = ImageOps.exif_transpose(img).convert("RGB")
    short = min(img.size)
    scale = max(CROP, min(576, short)) / short
    w, h = max(CROP, round(img.width * scale)), max(CROP, round(img.height * scale))
    if (w, h) != img.size:
        img = img.resize((w, h), Image.LANCZOS)
    cx, cy = (w - CROP) // 2, (h - CROP) // 2
    spots = [(0, cy), (cx, cy), (w - CROP, cy)] if w >= h else [(cx, 0), (cx, cy), (cx, h - CROP)]
    return np.stack([np.asarray(img.crop((x, y, x + CROP, y + CROP)), np.float32).transpose(2, 0, 1) / 255
                     for x, y in dict.fromkeys(spots)])


class Detector:
    def __init__(self, path: Path | None = None):
        import onnxruntime as ort

        from .model import sha256_file

        path = Path(path or ai_model_path())
        if not path.is_file():
            raise FileNotFoundError("The AI-picture detector isn't installed. Run `localsort setup` once.")
        if sha256_file(path) != AI_MODEL["sha256"]:
            raise RuntimeError(f"{path.name} doesn't match its expected checksum. "
                               "Delete it and run `localsort setup` again.")
        self._run = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"]).run

    def score(self, img: Image.Image) -> float:
        """0 to 1: how much it looks AI-made."""
        logits = [float(self._run(None, {"pixels": c[None]})[0][0]) for c in crops(img)]
        return float(1 / (1 + np.exp(-np.mean(logits))))


def shared() -> Detector:
    global _shared
    with _lock:
        if _shared is None:
            _shared = Detector()
        return _shared


def release() -> None:
    """Give back its memory (about 700 MB) after a long check."""
    global _shared
    with _lock:
        _shared = None


def check(source: Path | bytes, detector: Detector) -> tuple[float | None, dict | None]:
    """(score, mark): None for a picture too small to judge, or with no mark in the file."""
    mark = aimarks.read(source)
    with Image.open(io.BytesIO(source) if isinstance(source, bytes) else source) as img:
        if min(img.size) < SMALLEST:
            return None, mark
        return detector.score(img), mark


def verdict(score: float | None, mark: dict | None) -> str:
    """made | edited (the file says so), likely | maybe | unlikely (a guess), small."""
    if mark:
        return mark["kind"]
    if score is None:
        return "small"
    return "likely" if score >= LIKELY else "maybe" if score >= MAYBE else "unlikely"


def answer(score: float | None, mark: dict | None) -> dict:
    return {"verdict": verdict(score, mark), "score": score, "by": (mark or {}).get("by", "")}


def of(item: dict) -> dict | None:
    """The answer stored with a library photo, or None if it wasn't checked."""
    if item.get("ai_model") != AI_MODEL_TAG:
        return None
    return answer(item["ai_score"], json.loads(item["ai_mark"]) if item["ai_mark"] else None)


# --- the library ------------------------------------------------------------
def unchecked(index) -> list[tuple[int, str]]:
    from .organizer import LIVE

    return index.db.execute(f"SELECT id, dest FROM images WHERE {LIVE} AND ai_model IS NOT ? ORDER BY id",
                            (AI_MODEL_TAG,)).fetchall()


def store(index, image_id: int, score: float | None, mark: dict | None) -> None:
    from .organizer import LIVE

    # Not if it was locked or trashed in the meantime.
    index.db.execute(f"UPDATE images SET ai_score=?, ai_mark=?, ai_model=? WHERE id=? AND {LIVE}",
                     (score, json.dumps(mark) if mark else None, AI_MODEL_TAG, image_id))


def stored(index) -> dict[int, dict]:
    """Every checked photo's answer."""
    from .organizer import LIVE

    return {i: answer(s, json.loads(m) if m else None) for i, s, m in index.db.execute(
        f"SELECT id, ai_score, ai_mark FROM images WHERE {LIVE} AND ai_model=?", (AI_MODEL_TAG,))}


def scan(index, detector: Detector, progress=lambda done, total: None, should_stop=lambda: False) -> dict:
    """Check every photo not checked yet. Stopping keeps what's done."""
    todo = unchecked(index)
    found = done = 0
    for image_id, path in todo:
        if should_stop():
            break
        try:
            score, mark = check(Path(path), detector)
        except Exception:
            pass  # unreadable; the next run tries it again
        else:
            store(index, image_id, score, mark)
            index.commit()
            found += verdict(score, mark) in ("made", "edited", "likely")
        done += 1
        progress(done, len(todo))
    return {"scanned": done, "found": found, "stopped": done < len(todo)}
