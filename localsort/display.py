"""Turning photos into what the screen shows: thumbnails, full pictures, faces.

Everything is made in memory and sent only to LocalSort's own window; nothing
here writes a file. The aim is that a photo looks exactly as good on screen as
it is on disk:
- a JPEG, PNG or WebP that already fits the screen is sent as it is, not
  compressed a second time;
- anything smaller is scaled with a sharp filter from the full picture;
- colours are converted from the photo's own profile (phones save "Display P3")
  so they don't come out dull;
- odd kinds of picture (16-bit, transparent, CMYK) are converted properly.
"""

from __future__ import annotations

import io
import threading
from collections import OrderedDict
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms, ImageOps

# The screen asks for the width it needs (twice that on high-density screens).
THUMB_SIZES = (256, 512, 800, 1200)
SCREEN_SIDE = 2560  # "fits the window"; zooming in asks for the original
CACHE_BYTES = 192 * 1024 * 1024
ORIENTATION = 274

# Formats every browser engine shows by itself.
_AS_IS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp", "GIF": "image/gif"}
_SRGB = ImageCms.createProfile("sRGB")


def snap(size: int | None) -> int:
    """The thumbnail size to make for a request: the next one up."""
    want = size or 512
    return next((s for s in THUMB_SIZES if s >= want), THUMB_SIZES[-1])


def to_rgb(im: Image.Image) -> Image.Image:
    """Any picture as plain sRGB, transparent parts on white."""
    if im.mode.startswith("I") or im.mode == "F":  # 16-bit and scientific greyscale
        a = np.asarray(im, dtype=np.float32)
        top = 65535.0 if im.mode.startswith("I;16") or a.max(initial=0) > 255 else 255.0
        im = Image.fromarray((np.clip(a / top, 0, 1) * 255).astype(np.uint8), "L")
    icc = im.info.get("icc_profile")
    if im.mode in ("P", "LA", "PA", "La", "RGBa") or "transparency" in im.info:
        im = im.convert("RGBA")
    alpha = im.getchannel("A") if im.mode == "RGBA" else None
    if alpha is not None:
        im = im.convert("RGB")
    if icc and im.mode in ("RGB", "CMYK", "L"):
        try:
            im = ImageCms.profileToProfile(
                im, ImageCms.ImageCmsProfile(io.BytesIO(icc)), _SRGB, outputMode="RGB")
        except (ImageCms.PyCMSError, OSError, ValueError):
            pass  # a broken profile: show the colours as stored
    im = im.convert("RGB")
    if alpha is not None:
        page = Image.new("RGB", im.size, (255, 255, 255))
        page.paste(im, mask=alpha)
        im = page
    return im


def _jpeg(im: Image.Image, quality: int) -> bytes:
    buf = io.BytesIO()
    # No colour subsampling: it smears fine red and blue detail.
    im.save(buf, "JPEG", quality=quality, subsampling=0)
    return buf.getvalue()


def _scaled(im: Image.Image, side: int) -> Image.Image:
    """Upright sRGB copy whose longer side is at most `side`. Never enlarges."""
    if im.format == "JPEG":  # decode big JPEGs at 1/2, 1/4... size: several times faster
        im.draft(None, (side * 2, side * 2))
    # Set aside before converting: some conversions drop it.
    orientation = im.getexif().get(ORIENTATION, 1)
    rgb = to_rgb(im)
    turn = {2: Image.Transpose.FLIP_LEFT_RIGHT, 3: Image.Transpose.ROTATE_180,
            4: Image.Transpose.FLIP_TOP_BOTTOM, 5: Image.Transpose.TRANSPOSE,
            6: Image.Transpose.ROTATE_270, 7: Image.Transpose.TRANSVERSE,
            8: Image.Transpose.ROTATE_90}.get(orientation)
    w, h = rgb.size
    if max(w, h) > side:
        f = side / max(w, h)
        rgb = rgb.resize((max(1, round(w * f)), max(1, round(h * f))), Image.LANCZOS)
    return rgb.transpose(turn) if turn is not None else rgb


def thumbnail(src, side: int) -> bytes:
    with Image.open(src) as im:
        return _jpeg(_scaled(im, side), 88)


def picture(src, full: bool = False) -> tuple[bytes, str]:
    """(bytes, type) for looking at one photo. `src`: a path or a BytesIO.

    `full`: every pixel, for zooming in."""
    with Image.open(src) as im:
        fits = full or max(im.size) <= SCREEN_SIDE
        # Turned photos: every engine turns JPEGs itself, but not other formats.
        upright = im.format == "JPEG" or im.getexif().get(ORIENTATION, 1) in (0, 1)
        if im.format in _AS_IS and fits and upright and im.mode in ("RGB", "RGBA", "L", "P"):
            data = src.getvalue() if isinstance(src, io.BytesIO) else Path(src).read_bytes()
            return data, _AS_IS[im.format]
        return _jpeg(_scaled(im, max(im.size) if full else SCREEN_SIDE), 95 if full else 92), "image/jpeg"


def face(src, box: tuple[float, float, float, float], side: int = 480) -> bytes:
    """A square around a face. `box` is x, y, w, h as fractions of the upright photo."""
    x, y, w, h = box
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im)
        W, H = im.size
        half = min(max(w * W, h * H) * 0.9, W / 2, H / 2)
        # Slide the square inside the photo instead of cutting it off at an edge.
        cx = min(max((x + w / 2) * W, half), W - half)
        cy = min(max((y + h / 2) * H, half), H - half)
        info = im.info
        crop = im.crop((round(cx - half), round(cy - half), round(cx + half), round(cy + half)))
        crop.info = {k: v for k, v in info.items() if k in ("icc_profile", "transparency")}
        crop = to_rgb(crop)
        if max(crop.size) > side:
            crop = crop.resize((side, side), Image.LANCZOS)
        return _jpeg(crop, 90)


class Cache:
    """Recently made pictures, in memory only, shared safely between requests."""

    def __init__(self, limit: int = CACHE_BYTES):
        self._limit, self._size = limit, 0
        self._items: OrderedDict[tuple, bytes] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: tuple) -> bytes | None:
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
            return self._items.get(key)

    def put(self, key: tuple, data: bytes) -> None:
        with self._lock:
            old = self._items.pop(key, None)
            self._size += len(data) - (len(old) if old else 0)
            self._items[key] = data
            while self._size > self._limit and len(self._items) > 1:
                self._size -= len(self._items.popitem(last=False)[1])

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
            self._size = 0
