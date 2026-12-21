"""Photo quality: how sharp is it?

Sharpness is the variance of the Laplacian (a measure of fine edges) on a
512-pixel copy of the photo. It is computed on a 4x4 grid and the score is taken
from the sharpest regions, so a sharp subject on a soft background (portrait
style) or a photo with lots of plain sky is not mistaken for a blurry one.

Measured on sample photos: sharp photos score ~1000-11000; a sharp subject on a
soft background ~450; a small subject in plain sky ~200; the same photos
blurred by ~2 pixels score ~3-70.
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageOps

ANALYSIS_SIDE = 512
GRID = 4
DEFAULT_BLUR_THRESHOLD = 75.0  # below this a photo is flagged "possibly blurry"


def sharpness(img: Image.Image) -> float:
    g = ImageOps.exif_transpose(img).convert("L")
    g.thumbnail((ANALYSIS_SIDE, ANALYSIS_SIDE))
    a = np.asarray(g, dtype=np.float32)
    if a.shape[0] < 8 or a.shape[1] < 8:
        return 0.0
    lap = a[1:-1, :-2] + a[1:-1, 2:] + a[:-2, 1:-1] + a[2:, 1:-1] - 4 * a[1:-1, 1:-1]
    h, w = lap.shape
    tiles = [
        lap[i * h // GRID:(i + 1) * h // GRID, j * w // GRID:(j + 1) * w // GRID].var()
        for i in range(GRID) for j in range(GRID)
    ]
    # Mean of the 3 sharpest regions: the in-focus subject decides.
    return float(np.mean(sorted(tiles)[-3:]))


PIXSIG_SIDE = 16


def pixel_signature(img: Image.Image) -> bytes:
    """A 16 x 16 colour thumbnail, adjusted for brightness and contrast, as bytes.

    Duplicates are found with two checks that must both agree: the AI's idea of
    what's in the photo, and this signature of what the pixels actually look
    like. The AI alone thinks two different beaches are nearly the same photo;
    the pixels alone think two blank web pages are. Together, on 23,220 pairs of
    different real photos, they paired none by mistake."""
    a = np.asarray(ImageOps.exif_transpose(img).convert("RGB").resize(
        (PIXSIG_SIDE, PIXSIG_SIDE), Image.BILINEAR), dtype=np.float32)
    a = (a - a.mean(axis=(0, 1))) / (a.std(axis=(0, 1)) + 1e-6)
    v = a.ravel()
    return (v / max(float(np.linalg.norm(v)), 1e-12)).astype(np.float16).tobytes()


def pixel_similarity(a: bytes | None, b: bytes | None) -> float:
    if not a or not b:
        return 0.0
    va = np.frombuffer(a, dtype=np.float16).astype(np.float32)
    vb = np.frombuffer(b, dtype=np.float16).astype(np.float32)
    return float(va @ vb)


def analyze(img: Image.Image) -> dict:
    w, h = ImageOps.exif_transpose(img).size
    return {"sharpness": sharpness(img), "width": w, "height": h, "pixsig": pixel_signature(img)}
