"""Sort images into smart folders: <Category>/<Year>[/<Month>]/file.

Everything happens on the local disk. The index (tags, confidences) is a SQLite
file inside the destination folder, so it travels with your photos and is never
uploaded.
"""

from __future__ import annotations

import hashlib
import os
import json
import shutil
import sqlite3
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Iterable, Protocol

import numpy as np
from PIL import Image

from . import edit
from .categories import SENSITIVE_CATEGORIES
from .model import EMBED_MODEL, main_of
from .learning import ExampleBank, Habits, Lessons, apply_examples, apply_habits, to_blob
from .places import date_taken, position
from .taught import Taught, apply_taught
from .quality import analyze

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
try:  # Optional HEIC/HEIF support (iPhone photos)
    import pillow_heif  # type: ignore

    pillow_heif.register_heif_opener()
    IMAGE_EXTS |= {".heic", ".heif"}
except ImportError:
    pass

def is_sensitive(category: str) -> bool:
    """Documents and its subfolders (IDs, receipts, letters…) are sensitive."""
    return category.split("/", 1)[0] in SENSITIVE_CATEGORIES


REVIEW_FOLDER = "_Review"  # low-confidence images go here for a human to check
TRASH_FOLDER = "_Trash"  # removed photos wait here until you empty the trash
LIVE = "action IN ('copied','moved')"  # rows for photos that are in the library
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
    learned: bool = False  # category came from your past corrections
    text_chars: int = 0  # how much text OCR read from it (0 = none or not read)
    filed_by_text: bool = False  # moved to Documents/Screenshots because it's mostly text
    no_text: bool = False  # kept out of Documents/Screenshots because it has no text
    locked: bool = False  # encrypted into the locked folder right after sorting
    new_folder: bool = False  # went into a folder LocalSort created for it
    still_unlocked: list = field(default_factory=list)  # other copies to deal with


@dataclass
class SortOptions:
    move: bool = False
    dry_run: bool = False
    min_confidence: float = 0.5  # surer than this about the main folder, or it goes to Unsure
    by_month: bool = False
    batch_size: int = 16
    recursive: bool = True
    ocr: bool = True  # read text from Documents, Screenshots and unsure photos
    ocr_all: bool = False  # read text from every photo (slower)
    lock_sensitive: bool = False  # encrypt photos sorted into Documents straight away
    learn: bool = True  # let the photos you checked correct the sorter (learning.Lessons)
    together: bool = True  # settle unsure photos by the ones taken around the same time
    new_folders: bool = True  # create a folder for photos that fit none (e.g. Nature/Snow)


@dataclass
class RunSummary:
    run_id: str
    results: list[SortResult] = field(default_factory=list)

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for r in self.results:
            key = "Locked (encrypted)" if r.locked else (
                r.category if r.action not in ("error",) else "Errors")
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
    """Date from the photo itself, else its file name, else the file's own date."""
    return date_taken(path, img)[0]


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
        # Shared across the review server's threads, which take turns via a lock.
        # timeout: the watcher and the review screen may write at the same time.
        self.db = sqlite3.connect(d / "index.sqlite", check_same_thread=False, timeout=15)
        # Overwrite deleted data (e.g. text from a photo you locked) with zeros
        # instead of leaving it in unused parts of the file.
        self.db.execute("PRAGMA secure_delete = ON")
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
        # Columns added in v0.2 (review) and v0.3 (duplicates, blur, trash).
        # Older indexes are upgraded in place.
        have = {r[1] for r in self.db.execute("PRAGMA table_info(images)")}
        for col, decl in (
            ("reviewed", "INTEGER DEFAULT 0"),
            ("corrected_from", "TEXT"),
            ("embedding", "BLOB"),
            ("learned", "INTEGER DEFAULT 0"),
            ("sharpness", "REAL"),
            ("width", "INTEGER"),
            ("height", "INTEGER"),
            ("size", "INTEGER"),
            ("blur_ok", "INTEGER DEFAULT 0"),
            ("trashed_from", "TEXT"),
            ("ocr_text", "TEXT"),  # text read from the photo (v0.4), local only
            ("ocr_norm", "TEXT"),  # same, normalized for search
            ("ocr_done", "INTEGER DEFAULT 0"),
            ("filed_by_text", "INTEGER DEFAULT 0"),
            ("no_text", "INTEGER DEFAULT 0"),  # v0.8.1: not a document after all
            ("pixsig", "BLOB"),  # v0.12: 16x16 pixel signature, for duplicates
            ("embed_model", "TEXT"),  # v0.12: which model made the fingerprint
            ("lat", "REAL"),  # v0.16: where it was taken, for the map; local only
            ("lon", "REAL"),
            ("dated", "TEXT"),  # v0.16: how we know the date: photo | name | file
            ("ai_score", "REAL"),  # v0.17: how much it looks AI-made; local only
            ("ai_mark", "TEXT"),  # what the file itself says about AI
            ("ai_model", "TEXT"),  # which detector looked; NULL = not checked
            ("together", "INTEGER DEFAULT 0"),  # v0.18: filed with photos taken around it
            ("favourite", "INTEGER DEFAULT 0"),  # v0.19: you pressed the heart
            ("edited", "TEXT"),  # how it was turned and cropped (edit.py)
            ("judged", "TEXT"),  # how sharp and open-eyed the faces are (bestshot.py)
        ):
            if col not in have:
                self.db.execute(f"ALTER TABLE images ADD COLUMN {col} {decl}")
        # A photo can be listed in more folders than the one its file is in (v0.18).
        # origin: auto (another folder fits too) | you | no (you took it out).
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS also (image_id INTEGER, category TEXT, origin TEXT,"
            " PRIMARY KEY (image_id, category))"
        )
        self.auto_also = True  # show the automatic ones (a setting)
        if self.db.execute("PRAGMA user_version").fetchone()[0] < 18:
            for (image_id,) in self.db.execute(f"SELECT id FROM images WHERE {LIVE}").fetchall():
                self.suggest_second(image_id)
            self.db.execute("PRAGMA user_version = 18")
        from .trips import SCHEMA as TRIPS

        self.db.executescript(TRIPS)
        # Files a watch folder has already handled (so it needn't re-read them).
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS watch_seen (path TEXT PRIMARY KEY, size INTEGER,"
            " mtime REAL, status TEXT)"
        )
        # Folders this library has beyond the built-in list: ones LocalSort
        # created for photos that fit nowhere, and ones you made. Later sorts
        # use them too. descriptions: JSON list of words to match photos with.
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS folders (name TEXT PRIMARY KEY, descriptions TEXT,"
            " origin TEXT, created REAL)"
        )
        from .taught import SCHEMA as TAUGHT

        self.db.execute(TAUGHT)
        # Pairs you said are NOT duplicates (smaller id first).
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS not_duplicates (a INTEGER, b INTEGER, PRIMARY KEY (a, b))"
        )
        self.db.commit()

    def folders(self) -> dict[str, list[str]]:
        """This library's own folders: {name: descriptions}."""
        rows = self.db.execute("SELECT name, descriptions FROM folders ORDER BY created")
        return {name: json.loads(desc) for name, desc in rows}

    def new_folders(self) -> list[str]:
        """Folders LocalSort created by itself (shown with a "new" mark)."""
        return [r[0] for r in self.db.execute("SELECT name FROM folders WHERE origin='new'")]

    def add_folder(self, name: str, descriptions: list[str], origin: str) -> None:
        """origin: 'new' (LocalSort created it) or 'yours' (you did)."""
        self.db.execute(
            "INSERT OR IGNORE INTO folders VALUES (?,?,?,?)",
            (name, json.dumps(descriptions), origin, time.time()),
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

    def add(self, run_id, r: SortResult, sha, scores, taken, embedding=None,
            quality: dict | None = None, at: tuple[float, float] | None = None,
            dated: str | None = None) -> int:
        from .model import EMBED_MODEL

        q = quality or {}
        cur = self.db.execute(
            "INSERT OR REPLACE INTO images(run_id, source, dest, sha256, category, confidence,"
            " scores, taken, sensitive, action, created, embedding, learned,"
            " sharpness, width, height, size, filed_by_text, no_text, pixsig, embed_model,"
            " lat, lon, dated)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                run_id, str(r.source), str(r.dest), sha, r.category, r.confidence,
                json.dumps(scores), taken.isoformat(), int(is_sensitive(r.category)),
                r.action, time.time(), to_blob(embedding), int(r.learned),
                q.get("sharpness"), q.get("width"), q.get("height"),
                r.dest.stat().st_size if r.dest and r.dest.exists() else None,
                int(r.filed_by_text), int(r.no_text), q.get("pixsig"),
                EMBED_MODEL if embedding is not None else None,
                *(at or (None, None)), dated,
            ),
        )
        self.forget_also(cur.lastrowid)  # a deleted photo's number can be used again
        self.suggest_second(cur.lastrowid)
        return cur.lastrowid

    # --- a photo in two folders ----------------------------------------------
    def _also_sql(self) -> str:
        return "a.origin IN ('you', 'auto')" if self.auto_also else "a.origin = 'you'"

    def forget_also(self, image_id: int) -> None:
        """A photo left the library for good: so do its other folders and its trip."""
        self.db.execute("DELETE FROM also WHERE image_id=?", (image_id,))
        self.db.execute("DELETE FROM trip_photos WHERE image_id=?", (image_id,))

    def set_favourite(self, image_id: int, on: bool) -> dict:
        self.db.execute(f"UPDATE images SET favourite=? WHERE id=? AND {LIVE}", (int(on), image_id))
        self.db.commit()
        item = self.get(image_id)
        if item is None:
            raise KeyError(image_id)
        return item

    def suggest_second(self, image_id: int) -> None:
        """Work out again which other folder fits this photo too, if any. Photos you
        moved, or that follow one you sorted, only go where you said."""
        from .company import second_folder

        self.db.execute("DELETE FROM also WHERE image_id=? AND origin='auto'", (image_id,))
        row = self.db.execute("SELECT category, scores, corrected_from, learned FROM images"
                              " WHERE id=?", (image_id,)).fetchone()
        if row is None:
            return
        second = None if row[2] or row[3] else second_folder(json.loads(row[1] or "{}"), row[0])
        if second:
            self.db.execute("INSERT OR IGNORE INTO also VALUES (?,?,'auto')", (image_id, second))

    def set_also(self, image_id: int, category: str, on: bool, undo: bool = False) -> None:
        """You add a photo to another folder, or take it out again. Undoing that gives
        back a folder LocalSort had suggested as a suggestion."""
        from .company import second_folder

        item = self.get(image_id)
        if item is None:
            raise KeyError(image_id)
        if on and category == item["category"]:
            raise ValueError("The photo is already in this folder.")
        self.db.execute("INSERT OR REPLACE INTO also VALUES (?,?,?)",
                        (image_id, category, "you" if on else "no"))
        if undo:
            if not on:  # it wasn't listed there before
                self.db.execute("DELETE FROM also WHERE image_id=? AND category=?", (image_id, category))
            elif second_folder(item["scores"], item["category"]) == category:
                self.db.execute("UPDATE also SET origin='auto' WHERE image_id=? AND category=?",
                                (image_id, category))
        self.db.commit()

    # --- review screen ------------------------------------------------------
    COLUMNS = (
        "id, dest, category, confidence, scores, taken, reviewed, corrected_from, learned,"
        " sensitive, embedding IS NOT NULL, sharpness, width, height, size, blur_ok, action,"
        " trashed_from, sha256, ocr_done, ocr_text IS NOT NULL AND ocr_text != '', filed_by_text,"
        " no_text, ai_score, ai_mark, ai_model, together, favourite, edited, judged,"
        " (SELECT group_concat(a.origin || ':' || a.category, char(10)) FROM also a"
        " WHERE a.image_id=images.id AND a.origin<>'no' AND a.category<>images.category)"
    )

    def _row(self, row) -> dict:
        keys = ("id", "dest", "category", "confidence", "scores", "taken", "reviewed",
                "corrected_from", "learned", "sensitive", "has_embedding", "sharpness",
                "width", "height", "size", "blur_ok", "action", "trashed_from", "sha256",
                "ocr_done", "has_text", "filed_by_text", "no_text", "ai_score", "ai_mark", "ai_model",
                "together", "favourite", "edited", "judged", "also")
        d = dict(zip(keys, row))
        d["scores"] = json.loads(d["scores"] or "{}")
        for k in ("reviewed", "learned", "sensitive", "has_embedding", "blur_ok", "ocr_done",
                  "has_text", "filed_by_text", "no_text", "together", "favourite"):
            d[k] = bool(d[k])
        d["edited"], d["judged"] = (json.loads(d[k]) if d[k] else None for k in ("edited", "judged"))
        also = [x.partition(":")[::2] for x in (d["also"] or "").split("\n") if x]
        d["also"] = sorted(c for origin, c in also if origin == "you" or self.auto_also)
        return d

    def list_images(self, category: str | None = None, unreviewed_only: bool = False,
                    max_confidence: float | None = None, also: bool = False,
                    favourites: bool = False) -> list[dict]:
        """`also`: with photos that are only listed in this folder (see set_also)."""
        q = f"SELECT {self.COLUMNS} FROM images WHERE {LIVE}"
        args: list = []
        if category:
            test, targs = "{0}=?", [category]
            if "/" not in category:  # a main folder: with its subfolders
                test = "({0}=? OR substr({0}, 1, ?)=?)"
                targs = [category, len(category) + 1, category + "/"]
            where = test.format("category")
            args += targs
            if also:
                where += (f" OR id IN (SELECT a.image_id FROM also a WHERE {self._also_sql()}"
                          f" AND {test.format('a.category')})")
                args += targs
            q += f" AND ({where})"
        if unreviewed_only:
            q += " AND reviewed=0"
        if favourites:
            q += " AND favourite=1"
        if max_confidence is not None:
            q += " AND confidence<?"
            args.append(max_confidence)
        q += " ORDER BY reviewed ASC, confidence ASC, id ASC"
        return [self._row(r) for r in self.db.execute(q, args)]

    def get(self, image_id: int) -> dict | None:
        row = self.db.execute(
            f"SELECT {self.COLUMNS} FROM images WHERE id=?", (image_id,)
        ).fetchone()
        return self._row(row) if row else None

    def category_counts(self) -> dict[str, dict[str, int]]:
        out = {}
        for cat, total, todo in self.db.execute(
            "SELECT category, COUNT(*), SUM(reviewed=0) FROM images"
            f" WHERE {LIVE} GROUP BY category ORDER BY category"
        ):
            out[cat] = {"total": total, "unreviewed": todo or 0}
        return out

    def also_counts(self) -> dict[str, int]:
        """{folder: photos listed there whose file is in another folder}."""
        return dict(self.db.execute(
            "SELECT a.category, COUNT(*) FROM also a JOIN images i ON i.id=a.image_id"
            f" WHERE {self._also_sql()} AND i.action IN ('copied','moved')"
            " AND a.category<>i.category GROUP BY a.category"))

    def also_pairs(self) -> list[tuple[int, str]]:
        return self.db.execute(
            "SELECT a.image_id, a.category FROM also a JOIN images i ON i.id=a.image_id"
            f" WHERE {self._also_sql()} AND a.category<>i.category").fetchall()

    def before(self, item: dict) -> dict:
        """What undo_review needs to put a photo back after sorting it again."""
        auto = self.db.execute("SELECT category FROM also WHERE image_id=? AND origin='auto'", (item["id"],))
        return {"id": item["id"], "category": item["category"], "reviewed": item["reviewed"],
                "corrected_from": item["corrected_from"], "together": item["together"],
                "suggested": [c for (c,) in auto]}

    def set_embedding(self, image_id: int, embedding) -> None:
        from .model import EMBED_MODEL

        self.db.execute("UPDATE images SET embedding=?, embed_model=? WHERE id=?",
                        (to_blob(embedding), EMBED_MODEL, image_id))
        self.db.commit()

    def examples(self) -> ExampleBank | None:
        """Images you confirmed or corrected, used to sort similar ones the same way."""
        from .model import EMBED_MODEL

        rows = self.db.execute(
            "SELECT embedding, category, pixsig FROM images WHERE reviewed=1"
            f" AND embedding IS NOT NULL AND embed_model=? AND category != ? AND {LIVE}",
            (EMBED_MODEL, REVIEW_FOLDER),
        ).fetchall()
        # Photos in the folders you taught it too, unless you filed the same one since.
        rows += self.db.execute(
            "SELECT embedding, folder, pixsig FROM taught WHERE embed_model=?", (EMBED_MODEL,)).fetchall()
        return ExampleBank.from_rows(rows)

    def taught(self) -> Taught | None:
        """What it learned from folders you sorted before (localsort/taught.py)."""
        from .model import EMBED_MODEL
        from .taught import Taught

        rows = self.db.execute("SELECT embedding, folder FROM taught WHERE embed_model=?", (EMBED_MODEL,)).fetchall()
        if not rows:
            return None
        return Taught.from_rows(rows, self.db.execute(
            "SELECT embedding, category FROM images WHERE reviewed=1 AND embedding IS NOT NULL"
            f" AND embed_model=? AND category != ? AND {LIVE} ORDER BY id DESC LIMIT 1500",
            (EMBED_MODEL, REVIEW_FOLDER)).fetchall())

    def lessons(self, classifier) -> Lessons | None:
        """What your checked photos teach the sorter; None while there are too few."""
        from .model import EMBED_MODEL

        rows = self.db.execute(
            "SELECT embedding, category FROM images WHERE reviewed=1 AND embedding IS NOT NULL"
            f" AND embed_model=? AND category != ? AND {LIVE} ORDER BY id DESC",
            (EMBED_MODEL, REVIEW_FOLDER)).fetchall()
        own = {n for (n,) in self.db.execute("SELECT name FROM folders WHERE origin='yours'")}
        # Learning takes a moment, and a watched folder is sorted again and again.
        key = hash((tuple(rows), frozenset(own), tuple(classifier.names)))
        known = getattr(classifier, "known_lessons", None)
        if known is None or known[0] != key:
            known = classifier.known_lessons = (key, Lessons.learn(classifier, rows, own))
        return known[1]

    def habits(self) -> Habits | None:
        """Folders you keep moving photos between."""
        from .model import EMBED_MODEL

        return Habits.from_rows(self.db.execute(
            "SELECT embedding, category, CASE WHEN reviewed=1 THEN corrected_from END FROM images"
            f" WHERE embedding IS NOT NULL AND embed_model=? AND category != ? AND {LIVE}",
            (EMBED_MODEL, REVIEW_FOLDER)))

    # --- when and where ------------------------------------------------------
    def undated(self) -> list[tuple[int, str]]:
        """Photos whose date and place haven't been read yet (sorted before v0.16)."""
        return self.db.execute(
            f"SELECT id, dest FROM images WHERE dated IS NULL AND {LIVE} ORDER BY id").fetchall()

    def set_when_where(self, image_id: int, taken: datetime | None, dated: str,
                       at: tuple[float, float] | None) -> None:
        # Not if it was locked or trashed in the meantime.
        self.db.execute(
            f"UPDATE images SET taken=COALESCE(?, taken), dated=?, lat=?, lon=? WHERE id=? AND {LIVE}",
            (taken.isoformat() if taken else None, dated, *(at or (None, None)), image_id))

    def set_by_hand(self, ids: list[int], day: str | None = None, shift: int | None = None,
                    at: tuple[float, float] | None = None, nowhere: bool = False) -> list[list]:
        """Correct when and where photos were taken, in the library (the files stay as they
        are). day: the date for all of them; each keeps its time. shift: minutes to add, for a
        camera whose clock was wrong. at: the place; nowhere: take the place away.
        Returns what they were, for put_back."""
        before, rows = [], []
        for i in ids:
            got = self.db.execute(f"SELECT taken, dated, lat, lon FROM images WHERE id=? AND {LIVE}", (i,)).fetchone()
            if got is None:
                continue
            before.append([i, *got])
            taken, dated, lat, lon = got
            try:
                when = datetime.fromisoformat(taken) if taken else None
            except ValueError:
                when = None
            if day:
                d = datetime.fromisoformat(day)
                # The time in a file's own date is when it was copied: noon says as much.
                known = when is not None and dated not in ("file", None)
                when = d.replace(hour=when.hour, minute=when.minute, second=when.second) if known else d.replace(hour=12)
                dated = "photo" if dated == "photo" else "you"
            elif shift:
                if when is None:
                    continue
                try:
                    when, dated = when + timedelta(minutes=shift), "photo" if dated == "photo" else "you"
                except OverflowError:
                    raise ValueError("That moves the date too far.") from None
            if at:
                lat, lon = at
            elif nowhere:
                lat = lon = None
            rows.append((when.isoformat() if when else None, dated or "file", lat, lon, i))
        self.db.executemany("UPDATE images SET taken=?, dated=?, lat=?, lon=? WHERE id=?", rows)
        self.db.commit()
        return before

    def put_back(self, before: list[list]) -> None:
        self.db.executemany(f"UPDATE images SET taken=?, dated=?, lat=?, lon=? WHERE id=? AND {LIVE}",
                            [(t, d, a, o, i) for i, t, d, a, o in before])
        self.db.commit()

    # --- duplicates, blur, trash -------------------------------------------
    def live_with_embeddings(self) -> list[tuple[int, bytes | None, str]]:
        """(id, fingerprint or None, sha256) of photos in the library. Fingerprints
        made by an older model are left out: they can't be compared. An edited photo
        is no longer an exact copy of the ones it came from."""
        from .model import EMBED_MODEL

        return [(i, e if m == EMBED_MODEL else None, sha) for i, e, sha, m in self.db.execute(
            "SELECT id, embedding, sha256 || COALESCE(edited, ''), embed_model FROM images"
            f" WHERE {LIVE} ORDER BY id")]

    def pixel_signatures(self) -> dict[int, bytes]:
        return {i: p for i, p in self.db.execute(
            f"SELECT id, pixsig FROM images WHERE {LIVE} AND pixsig IS NOT NULL")}

    def not_duplicate_pairs(self) -> set[tuple[int, int]]:
        return {(a, b) for a, b in self.db.execute("SELECT a, b FROM not_duplicates")}

    def mark_not_duplicates(self, ids: list[int]) -> None:
        ids = sorted(set(ids))
        self.db.executemany(
            "INSERT OR IGNORE INTO not_duplicates(a, b) VALUES (?, ?)",
            [(a, b) for i, a in enumerate(ids) for b in ids[i + 1:]],
        )
        self.db.commit()

    def blurry(self, threshold: float) -> list[dict]:
        q = (f"SELECT {self.COLUMNS} FROM images WHERE {LIVE} AND blur_ok=0"
             " AND sharpness IS NOT NULL AND sharpness < ? ORDER BY sharpness ASC")
        return [self._row(r) for r in self.db.execute(q, (threshold,))]

    def trashed(self) -> list[dict]:
        q = f"SELECT {self.COLUMNS} FROM images WHERE action='trashed' ORDER BY id DESC"
        return [self._row(r) for r in self.db.execute(q)]

    def missing_quality(self, want_embeddings: bool = True) -> list[tuple[int, str, bool]]:
        """Photos sorted by an older version: (id, path, needs a new fingerprint)."""
        from .model import EMBED_MODEL

        rows = self.db.execute(
            "SELECT id, dest, embedding IS NOT NULL AND embed_model IS ?, sharpness IS NULL"
            f" OR size IS NULL OR pixsig IS NULL FROM images WHERE {LIVE}", (EMBED_MODEL,))
        return [(i, d, not fresh) for i, d, fresh, stale_quality in rows
                if stale_quality or (want_embeddings and not fresh)]

    def set_quality(self, image_id: int, quality: dict, size: int | None) -> None:
        self.db.execute(
            "UPDATE images SET sharpness=?, width=?, height=?, size=?, pixsig=? WHERE id=?",
            (quality["sharpness"], quality["width"], quality["height"], size,
             quality.get("pixsig"), image_id),
        )

    # --- text (OCR) and search ---------------------------------------------
    def set_text(self, image_id: int, text: str) -> None:
        from .ocr import normalize

        self.db.execute(
            "UPDATE images SET ocr_text=?, ocr_norm=?, ocr_done=1 WHERE id=?",
            (text, normalize(text), image_id),
        )

    def text(self, image_id: int) -> str | None:
        row = self.db.execute("SELECT ocr_text FROM images WHERE id=?", (image_id,)).fetchone()
        return row[0] if row else None

    def needs_text(self, categories: set[str] | None) -> list[tuple[int, str]]:
        """(id, path) of photos not read yet: in `categories`, or all if None."""
        rows = self.db.execute(
            f"SELECT id, dest, category FROM images WHERE {LIVE} AND ocr_done=0 ORDER BY id"
        ).fetchall()
        return [(i, d) for i, d, c in rows if categories is None or c in categories]

    def search(self, query: str, limit: int = 300) -> list[tuple[dict, list[str]]]:
        """Photos whose text, file name or folder contain every word of `query`.

        Matching ignores case, accents, punctuation and spaces, so 'grocery mart'
        finds 'GROCERYMART'. Returns (row, normalized words), best matches first."""
        from .ocr import normalize

        from .ocr import STOPWORDS

        words = [w for w in (normalize(x) for x in query.split()) if w]
        # Filler words ("a", "the", "of") match almost any text; skip them,
        # unless that's all there is.
        words = [w for w in words if w not in STOPWORDS] or words
        if not words:
            return []
        from .faces import names_by_image

        people = names_by_image(self.db)  # names you gave people in the photo
        hits = []
        for image_id, dest, category, norm in self.db.execute(
            f"SELECT id, dest, category, COALESCE(ocr_norm, '') FROM images WHERE {LIVE}"
        ):
            name = (normalize(Path(dest).name) + "|" + normalize(category) + "|"
                    + "|".join(normalize(n) for n in people.get(image_id, [])))
            if not all(w in norm or w in name for w in words):
                continue
            # Text matches count most; several mentions rank higher.
            score = sum(norm.count(w) * 2 + (w in name) for w in words)
            hits.append((score, image_id))
        hits.sort(key=lambda h: (-h[0], -h[1]))
        return [(self.get(i), words) for _, i in hits[:limit]]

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
    files: list[Path] | None = None,
    should_stop: Callable[[], bool] = lambda: False,
) -> RunSummary:
    """Sort images from `src` (or just `files`, for watch folders) into `dest`."""
    src, dest = src.resolve(), dest.resolve()
    if not src.is_dir():
        raise NotADirectoryError(f"Source folder not found: {src}")
    images = files if files is not None else find_images(src, opts.recursive, exclude=dest)
    run = RunSummary(run_id=datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6])
    index = None if opts.dry_run else Index(dest)
    if index:
        index.add_run(run.run_id, src, opts.move)
    # Your past corrections in this destination (read-only during a dry run).
    examples, habits, taught, library_folders = None, None, None, {}
    if (dest / INDEX_DIR / "index.sqlite").is_file():
        existing_index = index or Index(dest)
        examples, library_folders = existing_index.examples(), existing_index.folders()
        habits, taught = existing_index.habits(), existing_index.taught()
    from .discover import Discoverer, can_discover

    discoverer = None
    if can_discover(classifier):
        # Folders this library already has beyond the built-in list.
        classifier.add_folders(library_folders)
        classifier.lessons = None
        if opts.learn and examples is not None:
            classifier.lessons = existing_index.lessons(classifier)
        if opts.new_folders:
            discoverer = Discoverer(classifier)
    from .ocr import (
        MAYBE_TEXT_SCORE, OCR_CATEGORIES, best_text_folder, best_without_text_categories,
        get_reader, has_little_text, looks_like_document, text_weight,
    )

    # None if OCR isn't installed: sorting still works. Also used in a dry run
    # (reading changes nothing), so the preview matches the real result.
    reader = get_reader() if opts.ocr else None
    vault = None
    if opts.lock_sensitive and not opts.dry_run:
        from .vault import Vault

        vault = Vault(dest)
        if not vault.exists():
            raise ValueError("--lock-sensitive needs a locked folder: run `localsort lock-setup` first.")

    for batch in _batched(images, opts.batch_size):
        if should_stop():
            break
        to_lock: list[tuple[SortResult, int]] = []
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
        qualities = []
        for im in loaded:
            try:
                qualities.append(analyze(im))
            except Exception:
                qualities.append(None)
        preds = apply_examples(classifier.classify(loaded), examples,
                               [q.get("pixsig") if q else None for q in qualities])
        preds = apply_taught(apply_habits(preds, habits), taught, opts.min_confidence)
        for p, im, pred, quality in zip(ok_paths, loaded, preds, qualities):
            new_folder = discoverer.suggest(pred) if discoverer and not getattr(pred, "learned", False) else None
            if new_folder:
                if classifier.add_folders({new_folder: discoverer.descriptions(new_folder)}) and index:
                    index.add_folder(new_folder, discoverer.descriptions(new_folder), "new")
                pred = classifier.classify_embeddings(pred.embedding[None, :])[0]
                pred.category = new_folder
                pred.confidence = max(pred.main_scores.get(main_of(new_folder), 0.0),
                                      opts.min_confidence)
            confidence = pred.confidence
            category = pred.category if confidence >= opts.min_confidence else REVIEW_FOLDER
            learned = getattr(pred, "learned", False)
            text, filed_by_text, no_text = None, False, False
            in_text_folder = main_of(category) in OCR_CATEGORIES
            if reader and (
                opts.ocr_all or in_text_folder or category == REVIEW_FOLDER
                or text_weight(pred.scores) >= MAYBE_TEXT_SCORE
            ):
                try:
                    text = reader.read(im)
                except Exception:
                    text = None  # unreadable for OCR; `localsort ocr` can retry
                # Mostly text, e.g. a receipt the AI saw as Food: file it as a document.
                # Your own corrections (learned) always win.
                text_folder = best_text_folder(pred.scores)
                if (text and text_folder and not learned and not in_text_folder
                        and looks_like_document(text)):
                    category = text_folder
                    confidence = max(text_weight(pred.scores), opts.min_confidence)
                    filed_by_text = True
                # The reverse: the AI said Documents/Screenshots, but there's (almost)
                # no text, so it isn't one. Close-up portraits fool it into "ID photo".
                elif (main_of(pred.category) in OCR_CATEGORIES and not learned
                      and has_little_text(text)):
                    alt = best_without_text_categories(pred.scores)
                    if alt:
                        confidence = alt[1]
                        category = alt[0] if confidence >= opts.min_confidence else REVIEW_FOLDER
                        no_text = True
            taken, dated = date_taken(p, im)
            folder = target_folder(dest, category, taken, opts.by_month)
            r = SortResult(p, folder / p.name, category, confidence, "planned",
                           learned=learned, filed_by_text=filed_by_text, no_text=no_text,
                           text_chars=len(text or ""),
                           new_folder=bool(new_folder) and category == new_folder)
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
                        new_id = index.add(run.run_id, r, sha, pred.scores, taken,
                                           getattr(pred, "embedding", None), quality,
                                           position(im), dated)
                        if text is not None:
                            index.set_text(new_id, text)
                        if vault and is_sensitive(category):
                            to_lock.append((r, new_id))
            except Exception as e:
                r.action, r.error = "error", str(e)
            if not any(r is pending for pending, _ in to_lock):
                run.results.append(r)
                if progress:
                    progress(r)
            im.close()
        if index:
            index.commit()
        # Encrypt sensitive photos once their image files are closed.
        for r, new_id in to_lock:
            try:
                res = lock_image(dest, index, new_id, vault)
                r.locked, r.still_unlocked = True, res["still_unlocked"]
                r.dest = Path(index.get(new_id)["dest"])
            except Exception as e:
                r.error = f"sorted, but not locked: {e}"
            run.results.append(r)
            if progress:
                progress(r)
    if index and opts.together:
        from .company import file_together

        by_path = {str(r.dest): r for r in run.results if r.category == REVIEW_FOLDER and r.dest}
        rows = {i: d for i, d in index.db.execute(
            "SELECT id, dest FROM images WHERE run_id=? AND category=?", (run.run_id, REVIEW_FOLDER))}
        for m in file_together(dest, index, opts.min_confidence, run.run_id):
            r = by_path.get(rows[m["id"]])
            if r:
                r.category, r.dest, r.confidence = m["to"], Path(m["path"]), opts.min_confidence
    return run


def safe_category_name(name: str) -> str:
    """Validate a folder name typed by the user: "Name" or "Main/Sub".

    Rejects anything else path-like (more levels, .., drive letters, ...)."""
    parts = [part.strip() for part in name.strip().split("/")]
    if len(parts) > 2:
        raise ValueError("A folder can have one level of subfolder: Main/Sub.")
    bad = set('<>:"\\|?*')
    for part in parts:
        if (not part or part.startswith(".") or part.endswith(".")
                or any(c in bad or ord(c) < 32 for c in part)):
            raise ValueError(
                "Folder names can't be empty, start or end with a dot, or contain"
                " < > : \" \\ | ? *"
            )
        if len(part) > 60:
            raise ValueError("Folder names can be at most 60 characters.")
    if parts[0].startswith("_"):
        raise ValueError("Folder names starting with _ are kept for LocalSort itself.")
    return "/".join(parts)


def _remove_empty_parents(start: Path, dest: Path) -> None:
    parent = start
    while parent != dest and _is_within(parent, dest):
        try:
            parent.rmdir()
        except OSError:
            break
        parent = parent.parent


def _move_to_category(dest: Path, item: dict, new_cat: str) -> Path:
    """Move a photo from <dest>/<Old>/<rest> to <dest>/<New>/<rest>; returns the new path."""
    old = Path(item["dest"])
    if new_cat == item["category"]:
        return old
    if not old.is_file():
        raise FileNotFoundError(f"File is missing: {old}")
    rel = old.relative_to(dest / item["category"])  # e.g. 2024/07/IMG.jpg
    new_path = unique_path(dest / new_cat / rel)
    new_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(old), str(new_path))
    _remove_empty_parents(old.parent, dest)
    return new_path


def recheck_text_categories(dest: Path, index: Index, min_confidence: float = 0.5,
                            dry_run: bool = False, reader=None) -> list[dict]:
    """Move photos out of Documents/Screenshots when they have (almost) no text.

    For libraries sorted before this check existed. Only photos you haven't
    reviewed or taught LocalSort about are touched. Returns what moved (or would)."""
    from .ocr import OCR_CATEGORIES, best_without_text_categories, has_little_text

    dest = dest.resolve()
    changes = []
    for item in index.list_images():
        if item["category"] not in OCR_CATEGORIES or item["reviewed"] or item["learned"]:
            continue
        if item["filed_by_text"]:
            continue  # it was put there *because* of its text
        if not item["ocr_done"]:
            if reader is None:
                continue
            try:
                with Image.open(item["dest"]) as im:
                    index.set_text(item["id"], reader.read(im))
            except Exception:
                continue
        text = index.text(item["id"]) or ""
        if not has_little_text(text):
            continue
        alt = best_without_text_categories(item["scores"])
        if alt is None:
            continue
        new_cat = alt[0] if alt[1] >= min_confidence else REVIEW_FOLDER
        change = {"id": item["id"], "from": item["category"], "to": new_cat,
                  "confidence": alt[1], "path": item["dest"]}
        if not dry_run:
            new_path = _move_to_category(dest, item, new_cat)
            index.db.execute(
                "UPDATE images SET category=?, dest=?, confidence=?, no_text=1, sensitive=?"
                " WHERE id=?",
                (new_cat, str(new_path), alt[1], int(is_sensitive(new_cat)),
                 item["id"]))
            index.suggest_second(item["id"])
            change["path"] = str(new_path)
        changes.append(change)
    index.commit()
    return changes


def refile_unchecked(dest: Path, index: Index, classifier, opts: SortOptions,
                     progress: Callable[[int, int], None] = lambda done, total: None,
                     should_stop: Callable[[], bool] = lambda: False) -> list[dict]:
    """Sort photos you haven't checked again, with today's sorter and your habits.

    For libraries sorted by an older version. Works from the stored fingerprints,
    so it takes seconds. Left alone: photos you checked, ones filed because you
    filed the same photo before, anything decided by reading its text (Documents,
    Screenshots), and photos the sorter is unsure about now. Returns what moved,
    in the form undo_review needs."""
    from .discover import Discoverer, can_discover
    from .ocr import OCR_CATEGORIES

    dest = dest.resolve()
    rows = index.db.execute(
        "SELECT id, embedding FROM images WHERE reviewed=0 AND learned=0 AND filed_by_text=0"
        f" AND no_text=0 AND embedding IS NOT NULL AND embed_model=? AND {LIVE} ORDER BY id",
        (EMBED_MODEL,)).fetchall()
    habits, taught, moved = index.habits(), index.taught(), []
    discoverer = None
    if can_discover(classifier):
        classifier.add_folders(index.folders())
        classifier.lessons = index.lessons(classifier) if opts.learn else None
        if opts.new_folders:
            discoverer = Discoverer(classifier)
    for n, (image_id, blob) in enumerate(rows, 1):
        if should_stop():
            break
        if n % 20 == 0 or n == len(rows):
            progress(n, len(rows))
        item = index.get(image_id)
        if (item is None or item["reviewed"] or item["action"] not in ("copied", "moved")
                or main_of(item["category"]) in OCR_CATEGORIES):
            continue
        emb = np.frombuffer(blob, dtype=np.float32)
        pred = apply_taught(apply_habits(classifier.classify_embeddings(emb[None, :]), habits), taught,
                            opts.min_confidence)[0]
        new, confidence = pred.category, pred.confidence
        idea = discoverer.suggest(pred) if discoverer and not pred.learned else None
        if idea:
            new = idea
            confidence = opts.min_confidence
        if (new == item["category"] or confidence < opts.min_confidence
                or main_of(new) in OCR_CATEGORIES or is_sensitive(new)):
            continue
        before = index.before(item)
        try:
            path = _move_to_category(dest, item, new)
        except OSError:
            continue  # missing or in use: leave it
        if idea and classifier.add_folders({idea: discoverer.descriptions(idea)}):
            index.add_folder(idea, discoverer.descriptions(idea), "new")
        index.db.execute(
            "UPDATE images SET category=?, dest=?, confidence=?, scores=?, learned=?, sensitive=0, together=0"
            " WHERE id=?", (new, str(path), confidence, json.dumps(pred.scores),
                            int(pred.learned), image_id))
        index.suggest_second(image_id)
        index.commit()  # the file has moved, so the index must say so right away
        moved.append({**before, "to": new})
    if opts.together and not should_stop():
        from .company import file_together

        moved += file_together(dest, index, opts.min_confidence)
    return moved


def review_image(dest: Path, index: Index, image_id: int, category: str | None = None) -> dict:
    """Confirm an image's category, or move it to a different one.

    The file moves from <dest>/<Old>/<rest> to <dest>/<New>/<rest>, keeping the
    year/month folders. The image is marked reviewed, so it becomes an example
    the sorter learns from.
    """
    dest = dest.resolve()
    item = index.get(image_id)
    if item is None:
        raise KeyError(f"No image with id {image_id}")
    if item["action"] not in ("copied", "moved"):
        raise ValueError("This photo is in the trash. Restore it first.")
    old = Path(item["dest"])
    new_cat = safe_category_name(category) if category else item["category"]
    if new_cat == REVIEW_FOLDER:
        raise ValueError("Pick a real category; _Review is only for unsure images.")
    new_path = _move_to_category(dest, item, new_cat)
    index.db.execute(
        "UPDATE images SET category=?, dest=?, reviewed=1, sensitive=?,"
        " corrected_from=CASE WHEN ?<>category THEN COALESCE(corrected_from, category)"
        " ELSE corrected_from END WHERE id=?",
        (new_cat, str(new_path), int(is_sensitive(new_cat)), new_cat, image_id),
    )
    if new_cat != item["category"]:
        index.suggest_second(image_id)
    index.commit()
    return index.get(image_id)


def undo_review(dest: Path, index: Index, image_id: int, category: str, reviewed: bool,
                corrected_from: str | None, together: bool | None = None,
                suggested: list[str] | None = None) -> dict:
    """Put a photo back in `category` with its earlier review state (for Undo).
    `together` and `suggested` come from Index.before; None works them out again."""
    dest = dest.resolve()
    item = index.get(image_id)
    if item is None:
        raise KeyError(image_id)
    if item["action"] not in ("copied", "moved"):
        raise ValueError("This photo was moved to the trash; restore it instead.")
    if category != REVIEW_FOLDER:
        category = safe_category_name(category)
    new_path = _move_to_category(dest, item, category)
    index.db.execute(
        "UPDATE images SET category=?, dest=?, reviewed=?, corrected_from=?, sensitive=?"
        " WHERE id=?",
        (category, str(new_path), int(reviewed), corrected_from,
         int(is_sensitive(category)), image_id),
    )
    if together is not None:
        index.db.execute("UPDATE images SET together=? WHERE id=?", (int(together), image_id))
    index.suggest_second(image_id)
    if suggested is not None:
        index.db.execute("DELETE FROM also WHERE image_id=? AND origin='auto'", (image_id,))
        index.db.executemany("INSERT OR IGNORE INTO also VALUES (?,?,'auto')",
                             [(image_id, c) for c in suggested])
    index.commit()
    return index.get(image_id)


def trash_image(dest: Path, index: Index, image_id: int) -> dict:
    """Move a photo to <dest>/_Trash/<same sub-path>. Nothing is deleted."""
    dest = dest.resolve()
    item = index.get(image_id)
    if item is None:
        raise KeyError(image_id)
    if item["action"] == "trashed":
        return item
    old = Path(item["dest"])
    if not old.is_file() or not _is_within(old, dest):
        raise FileNotFoundError(f"File is missing: {old}")
    target = unique_path(dest / TRASH_FOLDER / old.relative_to(dest))
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(old), str(target))
    _remove_empty_parents(old.parent, dest)
    index.db.execute(
        "UPDATE images SET action='trashed', trashed_from=?, dest=? WHERE id=?",
        (item["action"] + "|" + str(old), str(target), image_id),
    )
    index.commit()
    return index.get(image_id)


def restore_image(dest: Path, index: Index, image_id: int) -> dict:
    """Put a trashed photo back where it was."""
    dest = dest.resolve()
    item = index.get(image_id)
    if item is None:
        raise KeyError(image_id)
    if item["action"] != "trashed":
        return item
    prev_action, _, old = (item["trashed_from"] or "").partition("|")
    cur = Path(item["dest"])
    if not cur.is_file():
        raise FileNotFoundError(f"File is missing from the trash: {cur}")
    target = unique_path(Path(old))
    if not _is_within(target, dest):
        raise ValueError("Original location is outside the library.")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(cur), str(target))
    _remove_empty_parents(cur.parent, dest)
    index.db.execute(
        "UPDATE images SET action=?, dest=?, trashed_from=NULL WHERE id=?",
        (prev_action or "copied", str(target), image_id),
    )
    index.commit()
    return index.get(image_id)


def empty_trash(dest: Path) -> int:
    """Permanently delete everything in <dest>/_Trash. Returns files deleted."""
    dest = dest.resolve()
    index = Index(dest)
    n = 0
    for item in index.trashed():
        p = Path(item["dest"])
        if p.is_file() and _is_within(p, dest / TRASH_FOLDER):
            p.unlink()
            n += 1
        index.db.execute("UPDATE images SET action='deleted' WHERE id=?", (item["id"],))
        index.forget_also(item["id"])
        edit.forget(dest, item["id"])
        from .faces import forget_image

        forget_image(index.db, item["id"])
    index.commit()
    trash = dest / TRASH_FOLDER
    if trash.is_dir():
        for d in sorted((x for x in trash.rglob("*") if x.is_dir()), reverse=True):
            try:
                d.rmdir()
            except OSError:
                pass
        try:
            trash.rmdir()
        except OSError:
            pass
    return n


def mark_sharp(index: Index, image_id: int) -> dict:
    """You looked at a 'possibly blurry' photo and want to keep it: stop flagging it."""
    index.db.execute("UPDATE images SET blur_ok=1 WHERE id=?", (image_id,))
    index.commit()
    item = index.get(image_id)
    if item is None:
        raise KeyError(image_id)
    return item


# --- locked folder -------------------------------------------------------------
def path_key(path: Path | str) -> str:
    """How the watcher remembers a file without storing its name."""
    return "sha256:" + hashlib.sha256(str(path).encode("utf-8")).hexdigest()


def lock_image(dest: Path, index: Index, image_id: int, vault) -> dict:
    """Encrypt a photo into the locked folder. Needs no passphrase.

    Returns {"id", "still_unlocked": [paths of other unlocked copies or very
    similar shots you may also want to lock or delete]}."""
    dest = dest.resolve()
    item = index.get(image_id)
    if item is None:
        raise KeyError(image_id)
    if item["action"] == "locked":
        return {"id": image_id, "still_unlocked": []}
    if item["action"] not in ("copied", "moved"):
        raise ValueError("Restore this photo from the trash before locking it.")
    path = Path(item["dest"])
    if not path.is_file() or not _is_within(path, dest):
        raise FileNotFoundError(f"File is missing: {path}")

    row = index.db.execute(
        "SELECT source, ocr_text, embedding, sha256 FROM images WHERE id=?", (image_id,)
    ).fetchone()
    source, ocr_text, emb_blob, sha = row

    # Other unlocked copies of this photo: same content, or a near-identical shot.
    still = [d for (d,) in index.db.execute(
        "SELECT dest FROM images WHERE sha256=? AND id!=? AND action IN"
        " ('copied','moved','trashed')", (sha, image_id))]
    if emb_blob:
        import numpy as np

        from .quality import pixel_similarity
        from .similarity import same_photo

        v = np.frombuffer(emb_blob, dtype=np.float32)
        v = v / max(float(np.linalg.norm(v)), 1e-12)
        sigs = index.pixel_signatures()
        for other_id, other_emb, _ in index.live_with_embeddings():
            if other_id == image_id or not other_emb:
                continue
            o = np.frombuffer(other_emb, dtype=np.float32)
            if len(o) != len(v):
                continue
            meaning = float(v @ o) / max(float(np.linalg.norm(o)), 1e-12)
            if same_photo(meaning, pixel_similarity(sigs.get(image_id), sigs.get(other_id))):
                still.append(index.get(other_id)["dest"])
    if source and Path(source).is_file() and Path(source) != path and item["action"] == "copied":
        try:
            if file_sha256(Path(source)) == sha:
                still.append(source)  # the original LocalSort copied from
        except OSError:
            pass

    header = {
        "name": path.name,
        "rel_path": str(path.relative_to(dest)),
        "category": item["category"],
        "taken": item["taken"],
        "source": source,
        "ocr_text": ocr_text,
        "action": item["action"],
        "reviewed": item["reviewed"],
        "favourite": item["favourite"],
        "edited": item["edited"],
    }
    kept = edit.original_of(dest, image_id) if item["edited"] else None
    blob = vault.encrypt(path.read_bytes(), header)
    target = vault.new_file_path()
    tmp = target.with_suffix(".part")
    with open(tmp, "wb") as f:
        f.write(blob)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(target)

    from .vault import best_effort_erase

    if kept is not None:  # the original of an edited photo is locked with it
        _original_blob(target).write_bytes(vault.encrypt(kept.read_bytes(), {"suffix": kept.suffix}))
        best_effort_erase(kept)
    best_effort_erase(path)
    _remove_empty_parents(path.parent, dest)
    # Keep only what's needed to know a locked photo exists and to skip
    # re-importing the same file: no name, folder, date, text or fingerprint.
    index.db.execute(
        "UPDATE images SET action='locked', dest=?, source=NULL, category='_Locked',"
        " taken=NULL, scores='{}', ocr_text=NULL, ocr_norm=NULL, ocr_done=1,"
        " embedding=NULL, corrected_from=NULL, sharpness=NULL, width=NULL, height=NULL,"
        " size=NULL, trashed_from=NULL, learned=0, filed_by_text=0, no_text=0,"
        " lat=NULL, lon=NULL, dated=NULL, ai_score=NULL, ai_mark=NULL, ai_model=NULL, together=0,"
        " favourite=0, edited=NULL, judged=NULL WHERE id=?",
        (str(target), image_id),
    )
    if source:
        index.db.execute("DELETE FROM watch_seen WHERE path IN (?, ?)",
                         (source, path_key(source)))
    index.db.execute("DELETE FROM not_duplicates WHERE a=? OR b=?", (image_id, image_id))
    index.forget_also(image_id)
    from .faces import forget_image

    forget_image(index.db, image_id)  # face data is biometric: never kept for locked photos
    index.commit()
    return {"id": image_id, "still_unlocked": sorted(set(still))}


def _original_blob(locked: Path) -> Path:
    """Where the original of an edited, locked photo is (encrypted too)."""
    return locked.with_name(locked.name + ".original")


def locked_items(index: Index) -> list[tuple[int, Path]]:
    return [(i, Path(d)) for i, d in index.db.execute(
        "SELECT id, dest FROM images WHERE action='locked' ORDER BY id")]


def unlock_image(dest: Path, index: Index, image_id: int, opened) -> dict:
    """Decrypt a locked photo back to where it was. Needs the unlocked vault."""
    from .ocr import normalize

    dest = dest.resolve()
    row = index.db.execute(
        "SELECT dest, action FROM images WHERE id=?", (image_id,)).fetchone()
    if row is None:
        raise KeyError(image_id)
    if row[1] != "locked":
        return index.get(image_id)
    blob_path = Path(row[0])
    header, data = opened.decrypt(blob_path.read_bytes())
    target = unique_path(dest / header["rel_path"])
    if not _is_within(target, dest):
        raise ValueError("Locked photo has an invalid location.")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    edited, second = header.get("edited"), _original_blob(blob_path)
    if edited and second.is_file():
        about, original = opened.decrypt(second.read_bytes())
        folder = edit.folder_of(dest)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{image_id}{Path('x' + about['suffix']).suffix}").write_bytes(original)
    else:
        edited = None
    text = header.get("ocr_text")
    index.db.execute(
        "UPDATE images SET action=?, dest=?, source=?, category=?, taken=?, ocr_text=?,"
        " ocr_norm=?, ocr_done=?, size=?, reviewed=?, favourite=?, edited=? WHERE id=?",
        (header.get("action") or "copied", str(target), header.get("source"),
         header["category"], header.get("taken"), text, normalize(text) if text else None,
         int(text is not None), len(data), int(bool(header.get("reviewed"))),
         int(bool(header.get("favourite"))), json.dumps(edited) if edited else None, image_id),
    )
    index.commit()
    blob_path.unlink(missing_ok=True)
    second.unlink(missing_ok=True)
    return index.get(image_id)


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
            kept = edit.original_of(dest, row_id) if (index.get(row_id) or {}).get("edited") else None
            if kept is not None:  # your own file goes back; the edited one goes beside it
                shutil.move(str(kept), str(unique_path(spath)))
                spath = spath.with_name(f"{spath.stem} (edited){dpath.suffix}")
            shutil.move(str(dpath), str(unique_path(spath)))
        elif action == "copied":
            if file_sha256(dpath) != sha:
                skipped += 1  # changed since sorting: keep it
                continue
            dpath.unlink()
        else:
            continue
        index.db.execute("DELETE FROM images WHERE id=?", (row_id,))
        index.forget_also(row_id)
        restored += 1
        _remove_empty_parents(dpath.parent, dest)  # now-empty year/category folders
    index.db.execute("UPDATE runs SET undone=1 WHERE run_id=?", (run_id,))
    index.commit()
    return restored, skipped
