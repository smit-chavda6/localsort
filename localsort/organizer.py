"""Sort images into smart folders: <Category>/<Year>[/<Month>]/file.

Everything happens on the local disk. The index (tags, confidences) is a SQLite
file inside the destination folder, so it travels with your photos and is never
uploaded.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable, Protocol

from PIL import Image

from .categories import SENSITIVE_CATEGORIES

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
try:  # Optional HEIC/HEIF support (iPhone photos)
    import pillow_heif  # type: ignore

    pillow_heif.register_heif_opener()
    IMAGE_EXTS |= {".heic", ".heif"}
except ImportError:
    pass

REVIEW_FOLDER = "_Review"  # low-confidence images go here for a human to check
INDEX_DIR = ".localsort"


class Classifier(Protocol):
    def classify(self, images: list[Image.Image]): ...


@dataclass
class SortResult:
    source: Path
    dest: Path | None
    category: str
    confidence: float
    action: str  # copied | moved | skipped-duplicate | error | planned
    error: str | None = None


@dataclass
class SortOptions:
    move: bool = False
    dry_run: bool = False
    min_confidence: float = 0.35
    by_month: bool = False
    batch_size: int = 16
    recursive: bool = True


@dataclass
class RunSummary:
    run_id: str
    results: list[SortResult] = field(default_factory=list)

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for r in self.results:
            key = r.category if r.action not in ("error",) else "Errors"
            out[key] = out.get(key, 0) + 1
        return dict(sorted(out.items()))


# ---------------------------------------------------------------------------
def find_images(src: Path, recursive: bool = True, exclude: Path | None = None) -> list[Path]:
    it = src.rglob("*") if recursive else src.glob("*")
    out = []
    for p in it:
        if not p.is_file() or p.suffix.lower() not in IMAGE_EXTS:
            continue
        if any(part.startswith(".") for part in p.relative_to(src).parts):
            continue  # hidden folders, including our own index
        if exclude is not None and _is_within(p, exclude):
            continue
        out.append(p)
    return sorted(out)


def _is_within(p: Path, parent: Path) -> bool:
    try:
        p.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def photo_date(path: Path, img: Image.Image | None = None) -> datetime:
    """Date taken from EXIF if present, else the file's modification time."""
    try:
        im = img or Image.open(path)
        exif = im.getexif()
        raw = exif.get_ifd(0x8769).get(36867) or exif.get(36867) or exif.get(306)
        if raw:
            return datetime.strptime(str(raw).strip()[:19], "%Y:%m:%d %H:%M:%S")
    except Exception:
        pass
    return datetime.fromtimestamp(path.stat().st_mtime)


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def unique_path(target: Path) -> Path:
    if not target.exists():
        return target
    stem, suffix = target.stem, target.suffix
    n = 1
    while True:
        cand = target.with_name(f"{stem} ({n}){suffix}")
        if not cand.exists():
            return cand
        n += 1


# ---------------------------------------------------------------------------
class Index:
    """Local SQLite index of every sorted image (for search, review and undo)."""

    def __init__(self, dest: Path):
        d = dest / INDEX_DIR
        d.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(d / "index.sqlite")
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS images (
                id INTEGER PRIMARY KEY,
                run_id TEXT, source TEXT, dest TEXT UNIQUE, sha256 TEXT,
                category TEXT, confidence REAL, scores TEXT,
                taken TEXT, sensitive INTEGER, action TEXT, created REAL
            );
            CREATE INDEX IF NOT EXISTS idx_sha ON images(sha256);
            CREATE INDEX IF NOT EXISTS idx_cat ON images(category);
            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY, started REAL, source TEXT, moved INTEGER, undone INTEGER DEFAULT 0
            );
            """
        )

    def known_hash(self, sha: str) -> str | None:
        row = self.db.execute(
            "SELECT dest FROM images WHERE sha256=? ORDER BY id DESC LIMIT 1", (sha,)
        ).fetchone()
        if row and Path(row[0]).exists():
            return row[0]
        return None

    def add_run(self, run_id: str, source: Path, moved: bool) -> None:
        self.db.execute(
            "INSERT INTO runs(run_id, started, source, moved) VALUES (?,?,?,?)",
            (run_id, time.time(), str(source), int(moved)),
        )
        self.db.commit()

    def add(self, run_id, r: SortResult, sha, scores, taken) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO images(run_id, source, dest, sha256, category, confidence,"
            " scores, taken, sensitive, action, created) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                run_id, str(r.source), str(r.dest), sha, r.category, r.confidence,
                json.dumps(scores), taken.isoformat(), int(r.category in SENSITIVE_CATEGORIES),
                r.action, time.time(),
            ),
        )

    def commit(self) -> None:
        self.db.commit()

    def last_run(self) -> tuple[str, bool] | None:
        row = self.db.execute(
            "SELECT run_id, moved FROM runs WHERE undone=0 ORDER BY started DESC LIMIT 1"
        ).fetchone()
        return (row[0], bool(row[1])) if row else None

    def run_items(self, run_id: str):
        return self.db.execute(
            "SELECT id, source, dest, sha256, action FROM images WHERE run_id=? ORDER BY id DESC",
            (run_id,),
        ).fetchall()


# ---------------------------------------------------------------------------
def target_folder(dest: Path, category: str, taken: datetime, by_month: bool) -> Path:
    folder = dest / category / f"{taken.year:04d}"
    if by_month:
        folder = folder / f"{taken.month:02d}"
    return folder


def _batched(items: list, n: int) -> Iterable[list]:
    for i in range(0, len(items), n):
        yield items[i : i + n]


def sort_images(
    src: Path,
    dest: Path,
    classifier: Classifier,
    opts: SortOptions,
    progress: Callable[[SortResult], None] | None = None,
) -> RunSummary:
    src, dest = src.resolve(), dest.resolve()
    if not src.is_dir():
        raise NotADirectoryError(f"Source folder not found: {src}")
    images = find_images(src, opts.recursive, exclude=dest)
    run = RunSummary(run_id=datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6])
    index = None if opts.dry_run else Index(dest)
    if index:
        index.add_run(run.run_id, src, opts.move)

    for batch in _batched(images, opts.batch_size):
        loaded, ok_paths = [], []
        for p in batch:
            try:
                im = Image.open(p)
                im.load()
                loaded.append(im)
                ok_paths.append(p)
            except Exception as e:  # unreadable / corrupt file
                r = SortResult(p, None, "Errors", 0.0, "error", f"cannot open: {e}")
                run.results.append(r)
                if progress:
                    progress(r)
        if not loaded:
            continue
        preds = classifier.classify(loaded)
        for p, im, pred in zip(ok_paths, loaded, preds):
            category = pred.category if pred.confidence >= opts.min_confidence else REVIEW_FOLDER
            taken = photo_date(p, im)
            folder = target_folder(dest, category, taken, opts.by_month)
            r = SortResult(p, folder / p.name, category, pred.confidence, "planned")
            try:
                if not opts.dry_run:
                    sha = file_sha256(p)
                    existing = index.known_hash(sha)
                    if existing:
                        r.dest, r.action = Path(existing), "skipped-duplicate"
                    else:
                        folder.mkdir(parents=True, exist_ok=True)
                        r.dest = unique_path(folder / p.name)
                        if opts.move:
                            shutil.move(str(p), str(r.dest))
                            r.action = "moved"
                        else:
                            shutil.copy2(p, r.dest)
                            r.action = "copied"
                        index.add(run.run_id, r, sha, pred.scores, taken)
            except Exception as e:
                r.action, r.error = "error", str(e)
            run.results.append(r)
            if progress:
                progress(r)
            im.close()
        if index:
            index.commit()
    return run


def undo_last(dest: Path) -> tuple[int, int]:
    """Undo the most recent run: move files back, or delete untouched copies.

    Returns (restored, skipped). A copy that was edited after sorting is kept.
    """
    dest = dest.resolve()
    index = Index(dest)
    last = index.last_run()
    if not last:
        return (0, 0)
    run_id, moved = last
    restored = skipped = 0
    for row_id, source, d, sha, action in index.run_items(run_id):
        dpath, spath = Path(d), Path(source)
        if not dpath.exists():
            skipped += 1
            continue
        if action == "moved":
            spath.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dpath), str(unique_path(spath)))
        elif action == "copied":
            if file_sha256(dpath) != sha:
                skipped += 1  # changed since sorting: keep it
                continue
            dpath.unlink()
        else:
            continue
        index.db.execute("DELETE FROM images WHERE id=?", (row_id,))
        restored += 1
        # Remove now-empty year/month/category folders.
        for parent in (dpath.parent, dpath.parent.parent, dpath.parent.parent.parent):
            try:
                if parent != dest and _is_within(parent, dest):
                    parent.rmdir()
            except OSError:
                break
    index.db.execute("UPDATE runs SET undone=1 WHERE run_id=?", (run_id,))
    index.commit()
    return restored, skipped
