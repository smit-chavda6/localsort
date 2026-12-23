"""Turn and crop photos in the library, and hide parts of them. The original is always kept.

The first time you change a photo, its file is copied to .localsort/originals.
Every later change starts again from that original, so nothing is lost by
changing your mind, and "Back to the original" puts the very same file back.
Your own folders outside the library are never touched.

An edit is {"turn": 0|90|180|270 clockwise, "crop": [x, y, w, h] or None, "hide":
[[x, y, w, h, "blur"|"solid"], ...]}: first the turn, then the hidden parts, then the
crop, all in fractions of the turned photo. "hide" is left out when there's nothing.

Hidden parts are painted over in the file itself. "solid" is one colour. "blur" keeps
at most CELLS coarse colours across the part, so there's no face to bring back; still,
letters and numbers can sometimes be guessed from coarse colours, so the screen
suggests "solid" for those.
"""

from __future__ import annotations

import json
import math
import os
import shutil
from pathlib import Path

from PIL import Image, ImageOps

from .quality import analyze

ORIGINALS = "originals"
CELLS = 6       # how many blocks of colour are left across a blurred part
MOST_HIDDEN = 200
SMALLEST = 16  # pixels; a crop smaller than this is a slip of the hand
_SAME_FORMAT = {"JPEG", "PNG", "WEBP", "TIFF", "BMP"}
_JPEG_SUFFIXES = {".jpg", ".jpeg", ".jfif", ".jpe"}


def clean(edit: dict | None) -> dict | None:
    """A checked copy of an edit; None when it changes nothing."""
    if not edit:
        return None
    turn, crop = edit.get("turn", 0), edit.get("crop")
    if type(turn) is not int or turn not in (0, 90, 180, 270):
        raise ValueError("A photo can be turned by 90, 180 or 270 degrees.")
    if crop is not None:
        if not isinstance(crop, (list, tuple)) or len(crop) != 4 or not all(
                type(v) in (int, float) and -0.001 <= v <= 1.001 for v in crop):
            raise ValueError("bad crop")
        x, y = max(0.0, float(crop[0])), max(0.0, float(crop[1]))
        w, h = min(1.0 - x, float(crop[2])), min(1.0 - y, float(crop[3]))
        if w <= 0 or h <= 0:
            raise ValueError("bad crop")
        crop = None if w > 0.998 and h > 0.998 else [round(v, 5) for v in (x, y, w, h)]
    hide = []
    for h in edit.get("hide") or []:
        if (not isinstance(h, (list, tuple)) or len(h) != 5 or h[4] not in ("blur", "solid") or not all(
                type(v) in (int, float) and -0.001 <= v <= 1.001 for v in h[:4])):
            raise ValueError("bad hidden part")
        x, y = max(0.0, float(h[0])), max(0.0, float(h[1]))
        w, t = min(1.0 - x, float(h[2])), min(1.0 - y, float(h[3]))
        if w > 0 and t > 0:
            hide.append([*(round(v, 5) for v in (x, y, w, t)), h[4]])
    if len(hide) > MOST_HIDDEN:
        raise ValueError("Too many hidden parts in one photo.")
    if not (turn or crop or hide):
        return None
    return {"turn": turn, "crop": crop, **({"hide": hide} if hide else {})}


# --- where a face is after an edit ---------------------------------------------
def map_box(box, old: dict | None, new: dict | None):
    """A box (x, y, w, h) on the photo with edit `old`, on the photo with edit `new`.
    It can fall outside 0..1: cropped away, but not forgotten."""
    x, y, w, h = box
    if old:
        if old["crop"]:
            cx, cy, cw, ch = old["crop"]
            x, y, w, h = cx + x * cw, cy + y * ch, w * cw, h * ch
        for _ in range(old["turn"] // 90):  # undo a turn: one step anticlockwise
            x, y, w, h = y, 1 - x - w, h, w
    if new:
        for _ in range(new["turn"] // 90):
            x, y, w, h = 1 - y - h, x, h, w
        if new["crop"]:
            cx, cy, cw, ch = new["crop"]
            x, y, w, h = (x - cx) / cw, (y - cy) / ch, w / cw, h / ch
    return x, y, w, h


# --- the picture -----------------------------------------------------------------
_TURN = {90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180, 270: Image.Transpose.ROTATE_90}


def cover(im: Image.Image, hide: list) -> Image.Image:
    """The picture with these parts painted over. Nothing of them is left."""
    im = im.convert("RGB") if im.mode not in ("RGB", "L", "RGBA") else im.copy()
    W, H = im.size
    for x, y, w, h, how in hide:
        # Outwards, so no edge of it shows.
        box = (int(x * W), int(y * H), min(W, math.ceil((x + w) * W)), min(H, math.ceil((y + h) * H)))
        size = (max(1, box[2] - box[0]), max(1, box[3] - box[1]))
        part = im.crop(box)
        if how == "solid":
            plain = {"L": 24, "RGB": (24, 24, 26), "RGBA": (24, 24, 26, 255)}[im.mode]
            im.paste(plain, box)
            continue
        k = CELLS / max(size)
        few = part.resize((max(1, round(size[0] * k)), max(1, round(size[1] * k))), Image.BOX)
        few = few.quantize(16).convert(im.mode) if im.mode == "RGB" else few  # and only a few colours
        im.paste(few.resize(size, Image.BICUBIC), box)
    return im


def _write(original: Path, edit: dict, folder: Path) -> tuple[Path, str]:
    """The edited picture in a temporary file, and the suffix it should have."""
    with Image.open(original) as im:
        if getattr(im, "is_animated", False) and im.format != "MPO":
            raise ValueError("LocalSort can't change moving pictures.")
        fmt = "JPEG" if im.format == "MPO" else im.format
        im.load()
        icc = im.info.get("icc_profile")
        dpi = im.info.get("dpi")
        up = ImageOps.exif_transpose(im)
        # The date, the camera and the place stay in the file. Not its small built-in
        # preview, which would still show what was cropped away.
        exif = up.getexif()
        exif.pop(0x0112, None)
        if edit["turn"]:
            up = up.transpose(_TURN[edit["turn"]])
        if edit.get("hide"):
            up = cover(up, edit["hide"])
        if edit["crop"]:
            W, H = up.size
            x, y, w, h = edit["crop"]
            box = (round(x * W), round(y * H), round((x + w) * W), round((y + h) * H))
            if min(box[2] - box[0], box[3] - box[1]) < SMALLEST:
                raise ValueError("That crop is too small.")
            up = up.crop(box)
        suffix = original.suffix
        if fmt not in _SAME_FORMAT:
            # HEIC and other formats that can't be written without risk become JPEG;
            # a still GIF keeps its exact colours as PNG.
            fmt, suffix = ("PNG", ".png") if fmt == "GIF" else ("JPEG", ".jpg")
        if fmt == "JPEG" and suffix.lower() not in _JPEG_SUFFIXES:
            suffix = ".jpg"
        opts: dict = {}
        if icc:
            opts["icc_profile"] = icc
        if dpi and fmt in ("JPEG", "PNG", "TIFF"):
            opts["dpi"] = dpi
        if fmt == "JPEG":
            opts.update(quality=95, subsampling=0)
            if up.mode not in ("RGB", "L", "CMYK"):
                up = up.convert("RGB")
        elif fmt == "WEBP":
            opts.update(quality=95, method=4)
        if fmt in ("JPEG", "PNG", "WEBP", "TIFF") and len(exif):
            opts["exif"] = exif
        tmp = folder / f".localsort-edit-{os.getpid()}.part"
        up.info = {}
        try:
            up.save(tmp, fmt, **opts)
        except Exception:
            if "exif" not in opts:
                raise
            opts.pop("exif")  # unusual notes from the camera: keep the picture anyway
            up.save(tmp, fmt, **opts)
    return tmp, suffix


# --- the library --------------------------------------------------------------------
def folder_of(dest: Path) -> Path:
    from .organizer import INDEX_DIR

    return Path(dest) / INDEX_DIR / ORIGINALS


def original_of(dest: Path, image_id: int) -> Path | None:
    """The kept original of an edited photo."""
    folder = folder_of(dest)
    return next(iter(folder.glob(f"{image_id}.*")), None) if folder.is_dir() else None


def forget(dest: Path, image_id: int) -> None:
    kept = original_of(dest, image_id)
    if kept is not None:
        kept.unlink(missing_ok=True)


def apply(dest: Path, index, image_id: int, edit: dict | None, embedder=None) -> dict:
    """Give a photo this edit (None: back to the original). Returns the photo."""
    from .organizer import _is_within, unique_path

    dest = Path(dest).resolve()
    item = index.get(image_id)
    if item is None:
        raise KeyError(image_id)
    if item["action"] not in ("copied", "moved"):
        raise ValueError("This photo isn't in the library any more.")
    path = Path(item["dest"])
    if not path.is_file() or not _is_within(path, dest):
        raise FileNotFoundError("This photo is no longer in its folder.")
    edit, old = clean(edit), item["edited"]
    if edit == old:
        return item
    kept = original_of(dest, image_id) if old else None
    if old and kept is None:
        raise FileNotFoundError("The original of this photo is missing, so it can't be changed again.")
    made_copy = False
    if kept is None:
        folder = folder_of(dest)
        folder.mkdir(parents=True, exist_ok=True)
        forget(dest, image_id)  # left by a photo that had this number before
        kept = folder / f"{image_id}{path.suffix}"
        part = kept.with_name(kept.name + ".part")
        shutil.copy2(path, part)
        part.replace(kept)
        made_copy = True
    try:
        if edit:
            tmp, suffix = _write(kept, edit, path.parent)
        else:
            tmp, suffix = path.parent / f".localsort-edit-{os.getpid()}.part", kept.suffix
            shutil.copy2(kept, tmp)
    except Exception:
        if made_copy:
            kept.unlink(missing_ok=True)
        raise
    target = path
    if suffix.lower() != path.suffix.lower():
        target = unique_path(path.with_suffix(suffix))
    tmp.replace(target)
    if target != path:
        path.unlink()
    with Image.open(target) as im:
        im.load()
        index.set_quality(image_id, analyze(im), target.stat().st_size)
        if embedder is not None:
            try:
                index.set_embedding(image_id, embedder(im))
            except Exception:
                pass  # only finding look-alikes uses it
    index.db.execute("UPDATE images SET dest=?, edited=?, judged=NULL WHERE id=?",
                     (str(target), json.dumps(edit) if edit else None, image_id))
    _move_faces(index, image_id, old, edit)
    index.commit()
    if edit is None:
        kept.unlink(missing_ok=True)
    return index.get(image_id)


def _move_faces(index, image_id: int, old: dict | None, new: dict | None) -> None:
    from .faces import ensure_tables

    ensure_tables(index.db)
    for face_id, *box in index.db.execute(
            "SELECT id, x, y, w, h FROM faces WHERE image_id=?", (image_id,)).fetchall():
        index.db.execute("UPDATE faces SET x=?, y=?, w=?, h=? WHERE id=?",
                         (*map_box(box, old, new), face_id))
