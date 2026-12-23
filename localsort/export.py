"""Export photos as a ZIP file, on this computer.

- Pick a folder, a year, a person or a search; the ZIP mirrors the library
  (Category/Year/photo.jpg).
- Location is removed by default. Phone photos usually carry the GPS position
  where they were taken (often your home). For JPEGs only that part of the file
  header is removed: the image itself is not re-saved, so its quality and
  pixels are exactly the same. PNGs with a location are re-saved without it
  (PNG is lossless, so pixels are still identical). For other formats that
  carry a location (HEIC, WebP, TIFF), it can't be removed safely without
  re-encoding, so they're left out unless you keep locations, and you're told.
- Locked photos are never exported: a normal ZIP would undo their encryption.
"""

from __future__ import annotations

import io
import struct
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

GPS_TAG = 0x8825
XMP_GPS_MARKERS = (b"GPSLatitude", b"GPSLongitude", b"exif:GPS")


@dataclass
class ExportStats:
    files: int = 0
    bytes: int = 0
    location_removed: int = 0
    skipped_location: list[str] = field(default_factory=list)  # couldn't strip safely
    missing: list[str] = field(default_factory=list)


# --- location removal ------------------------------------------------------------
def _has_gps(img: Image.Image) -> bool:
    try:
        exif = img.getexif()
        return GPS_TAG in exif and bool(exif.get_ifd(GPS_TAG))
    except Exception:
        return False


def _jpeg_segments(data: bytes):
    """Yield (marker, start, end) for header segments up to the image data."""
    if data[:2] != b"\xff\xd8":
        raise ValueError("not a JPEG")
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            raise ValueError("bad JPEG marker")
        marker = data[i + 1]
        if marker == 0xDA:  # start of image data: header ends here
            return
        if marker == 0xFF:  # padding
            i += 1
            continue
        (length,) = struct.unpack(">H", data[i + 2:i + 4])
        yield marker, i, i + 2 + length
        i += 2 + length


def strip_jpeg_location(data: bytes) -> tuple[bytes, bool]:
    """Remove GPS from a JPEG's EXIF (and XMP), without touching the image data."""
    out = bytearray(data[:2])
    changed = False
    last = 2
    for marker, start, end in _jpeg_segments(data):
        segment = data[start:end]
        payload = segment[4:]
        if marker == 0xE1 and payload.startswith(b"Exif\x00\x00"):
            exif = Image.Exif()
            exif.load(payload[6:])
            if GPS_TAG in exif:
                del exif[GPS_TAG]
                new_payload = exif.tobytes()  # includes the "Exif\0\0" header
                if len(new_payload) + 2 > 0xFFFF:
                    raise ValueError("EXIF too large")
                segment = b"\xff\xe1" + struct.pack(">H", len(new_payload) + 2) + new_payload
                changed = True
        elif marker == 0xE1 and any(m in payload for m in XMP_GPS_MARKERS):
            segment = b""  # XMP block that records a location: drop it
            changed = True
        out += data[last:start] + segment
        last = end
    out += data[last:]
    return bytes(out), changed


def remove_location(data: bytes, name: str) -> tuple[bytes | None, bool]:
    """(photo bytes without location, whether anything was removed).

    Returns (None, False) when the photo has a location that can't be removed
    without re-encoding it."""
    try:
        with Image.open(io.BytesIO(data)) as im:
            fmt = im.format
            has_gps = _has_gps(im) or any(m in data for m in XMP_GPS_MARKERS)
            if not has_gps:
                return data, False
            if fmt == "JPEG":
                new, changed = strip_jpeg_location(data)
                return new, changed
            if fmt == "PNG":
                im.load()
                buf = io.BytesIO()
                params = {}
                if "icc_profile" in im.info:
                    params["icc_profile"] = im.info["icc_profile"]
                im.save(buf, "PNG", **params)  # no exif/XMP passed: location dropped
                return buf.getvalue(), True
    except Exception:
        pass
    return None, False


# --- choosing photos --------------------------------------------------------------
def select(index, folders: list[str] | None = None, year: int | None = None,
           person_id: int | None = None, query: str | None = None, clip=None) -> list[dict]:
    """Photos in the library matching every filter given. Locked photos never match."""
    items = index.list_images()
    if folders:
        # A main folder ("Travel") includes its subfolders ("Travel/Beaches").
        wanted = {f.lower() for f in folders}
        # Photos that are only listed in a folder count too.
        items = [i for i in items if any(
            c.lower() in wanted or c.split("/")[0].lower() in wanted for c in (i["category"], *i["also"]))]
    if year:
        items = [i for i in items if (i["taken"] or "").startswith(f"{year:04d}")]
    if person_id is not None:
        from .faces import person_photos

        ids = {image_id for image_id, _ in person_photos(index, person_id)}
        items = [i for i in items if i["id"] in ids]
    if query:
        ids = {r["id"] for r, _ in index.search(query, limit=100000)}
        from .faces import people_named

        named = people_named(index, query)
        if named:
            from .faces import person_photos

            for p in named:
                ids |= {image_id for image_id, _ in person_photos(index, p["id"])}
        elif clip is not None:
            from .picture_search import PictureSearch

            matches, _ = PictureSearch(clip).search(index, query, limit=100000)
            ids |= {i for i, _ in matches}
        items = [i for i in items if i["id"] in ids]
    return sorted(items, key=lambda i: i["dest"])


# --- writing -------------------------------------------------------------------------
def _safe_arcname(rel: Path) -> str:
    parts = [p for p in rel.parts if p not in ("", ".", "..")]
    return "/".join(parts) or "photo"


def write_zip(items: list[dict], library: Path, out, keep_location: bool = False,
              progress=None) -> ExportStats:
    """Write the photos to `out` (a path or a writable binary stream)."""
    library = Path(library).resolve()
    stats = ExportStats()
    used: set[str] = set()
    # Photos are already compressed: store them as they are (fast, no size gain lost).
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
        for n, item in enumerate(items, 1):
            path = Path(item["dest"])
            try:
                rel = path.resolve().relative_to(library)
                data = path.read_bytes()
            except (OSError, ValueError):
                stats.missing.append(path.name)
                continue
            if not keep_location:
                new, removed = remove_location(data, path.name)
                if new is None:
                    stats.skipped_location.append(str(rel))
                    continue
                data = new
                stats.location_removed += int(removed)
            arc = _safe_arcname(rel)
            base, dot, ext = arc.rpartition(".")
            k = 1
            while arc in used:
                arc = f"{base} ({k}).{ext}" if dot else f"{arc} ({k})"
                k += 1
            used.add(arc)
            info = zipfile.ZipInfo(arc, date_time=_zip_time(path))
            info.compress_type = zipfile.ZIP_STORED
            zf.writestr(info, data)
            stats.files += 1
            stats.bytes += len(data)
            if progress:
                progress(n, len(items))
    return stats


def _zip_time(path: Path):
    import time

    try:
        t = time.localtime(path.stat().st_mtime)
        return (max(1980, t.tm_year), t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec)
    except OSError:
        return (1980, 1, 1, 0, 0, 0)


def preview(items: list[dict], keep_location: bool = False) -> dict:
    """What an export would contain, without writing anything."""
    total = with_location = 0
    cannot: list[str] = []
    for item in items:
        p = Path(item["dest"])
        try:
            size = p.stat().st_size
            with Image.open(p) as im:
                gps = _has_gps(im)
                fmt = im.format
        except Exception:
            continue
        if not gps:
            with open(p, "rb") as f:
                head = f.read(256 * 1024)  # XMP usually sits in the first part of the file
            gps = any(m in head for m in XMP_GPS_MARKERS)
        if gps:
            with_location += 1
            if not keep_location and fmt not in ("JPEG", "PNG"):
                cannot.append(str(p))
                continue
        total += size
    return {"files": len(items) - len(cannot), "bytes": total,
            "with_location": with_location, "left_out": cannot,  # full paths
            "left_out_names": [Path(c).name for c in cannot]}
