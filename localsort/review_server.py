"""Review screen: a small web page served only to this computer.

Privacy and safety:
- Listens on 127.0.0.1 only, so other devices on your Wi-Fi can't reach it.
- Every URL contains a random secret, so other programs and websites on this
  computer can't guess it.
- Requests whose Host header isn't 127.0.0.1/localhost are refused (stops
  "DNS rebinding" tricks from websites).
- Changes need a custom header that other websites' scripts can't send.
- The page loads nothing from the internet (enforced by Content-Security-Policy),
  and the offline guard blocks this process from making any outbound connection.
"""

from __future__ import annotations

import io
import json
import re
import secrets
import sqlite3
import threading
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from PIL import Image, UnidentifiedImageError

from .duplicates import DEFAULT_SIMILARITY, find_groups, reclaimable_bytes
from .organizer import (
    REVIEW_FOLDER, Index, _is_within, is_sensitive, lock_image, locked_items, mark_sharp, restore_image,
    review_image, safe_category_name, trash_image, unlock_image,
)
from .ocr import OCR_CATEGORIES, get_reader, snippet
from .picture_search import PictureSearch
from .places import date_taken, find_places, name_of, position
from .quality import DEFAULT_BLUR_THRESHOLD
from .vault import Vault, VaultError
from . import aidetect
from . import bestshot
from . import faces as face_data
from . import display
from . import edit
from . import export as exporter
from . import find
from . import quick
from . import trips
from . import words

AUTO_LOCK_SECONDS = 600  # the locked folder closes again after 10 idle minutes

# The review screen is built from frontend/ (Svelte + TypeScript, compiled by Vite)
# into localsort/web. Only files in there, of these types, are ever served.
WEB_PATH = re.compile(r"^(?:assets|fonts)/[A-Za-z0-9._-]+$")
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".woff2": "font/woff2",
                 ".txt": "text/plain; charset=utf-8"}
SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; font-src 'self';"
        " connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cache-Control": "no-store",
}
CSRF_HEADER = "X-LocalSort"


class ReviewApp:
    """State shared by all requests: the destination folder, its index, and helpers."""

    def __init__(self, dest: Path, categories: list[str], embedder=None,
                 similarity: float = DEFAULT_SIMILARITY,
                 blur_threshold: float = DEFAULT_BLUR_THRESHOLD, clip=None):
        self.dest = Path(dest).resolve()
        if not (self.dest / ".localsort" / "index.sqlite").is_file():
            raise FileNotFoundError(
                f"No LocalSort index in {self.dest}. Sort some images into it first."
            )
        self.categories = categories
        self.embedder = embedder  # callable(Image) -> embedding, or None
        self.token = secrets.token_urlsafe(24)
        self.lock = threading.Lock()  # SQLite connection + file moves, one at a time
        self.index = Index(self.dest)
        self._thumbs = display.Cache()
        self.similarity = similarity
        self.blur_threshold = blur_threshold
        self._groups: list[dict] | None = None  # duplicate groups, cached until a change
        self.pictures = PictureSearch(clip) if clip is not None else None
        self._data_version = None
        self._trips: list[dict] | None = None  # trips and events, cached until a change
        self._trip_undo: dict[str, tuple] = {}
        self._when_undo: dict[str, list] = {}
        self._moments: list[list[int]] | None = None  # shots of the same moment, same
        self._judging = False  # looking at sharpness and eyes
        self._unjudged: set[int] = set()  # photos that couldn't be looked at
        self._dating = False  # reading dates and places of an older library
        self.vault = Vault(self.dest)
        self._open_vault = None  # OpenVault while unlocked; private key in memory only
        self._vault_used = 0.0
        self._locked_thumbs = display.Cache()  # emptied when the folder closes

    def _changed(self) -> None:
        """Call (holding the lock) after any change to the library."""
        self._groups = None
        self._trips = None
        self._moments = None
        if self.pictures:
            self.pictures.invalidate()

    # --- locked folder -------------------------------------------------------
    def _opened(self, used: bool = True):
        """(Holding the lock.) The unlocked vault, or None. Re-locks when idle.

        `used=False` for the screen's own background checks: only what you do
        counts as using the locked folder, or it would never close by itself."""
        import time

        if self._open_vault is not None and time.time() - self._vault_used > AUTO_LOCK_SECONDS:
            self._close_vault()
        if used and self._open_vault is not None:
            self._vault_used = time.time()
        return self._open_vault

    def _close_vault(self) -> None:
        self._open_vault = None
        self._locked_thumbs.clear()

    def vault_status(self) -> dict:
        with self.lock:
            opened = self._opened(used=False) is not None
            count = len(locked_items(self.index))
        return {"set_up": self.vault.exists(), "open": opened, "count": count,
                "auto_lock_minutes": AUTO_LOCK_SECONDS // 60}

    def unlock_vault(self, passphrase: str) -> None:
        import time

        try:
            opened = self.vault.unlock(passphrase)
        except VaultError:
            time.sleep(1.0)  # slow down guessing (scrypt already makes each try costly)
            raise
        with self.lock:
            self._open_vault, self._vault_used = opened, time.time()

    def change_passphrase(self, body: dict) -> None:
        """New passphrase, proving it's you with the old one or the recovery key."""
        import time

        new, old, recovery = (body.get(k) for k in ("new", "passphrase", "recovery_key"))
        if not isinstance(new, str) or not (isinstance(old, str) or isinstance(recovery, str)):
            raise ValueError("Enter the current passphrase or the recovery key, and a new passphrase.")
        try:
            self.vault.change_passphrase(new, passphrase=old, recovery_key=recovery or None)
        except VaultError:
            time.sleep(1.0)
            raise
        self.lock_vault()

    def lock_vault(self) -> None:
        with self.lock:
            self._close_vault()

    def locked_list(self) -> dict:
        with self.lock:
            opened = self._opened()
            items = locked_items(self.index)
            if opened is None:
                return {"open": False, "images": []}
            out = []
            for image_id, blob in items:
                try:
                    h = opened.header(blob.read_bytes())
                except Exception:
                    out.append({"id": image_id, "name": "(damaged locked file)", "folder": "",
                                "locked": True, "missing": True, "has_text": False})
                    continue
                out.append({
                    "id": image_id, "name": h["name"],
                    "folder": str(Path(h["rel_path"]).parent), "category": h["category"],
                    "taken": h.get("taken"), "has_text": bool(h.get("ocr_text")),
                    "locked": True, "missing": False,
                })
        return {"open": True, "images": out}

    def locked_bytes(self, image_id: int) -> tuple[dict, bytes] | None:
        """Decrypted (header, photo) of a locked photo, or None if not locked/open."""
        with self.lock:
            row = self.index.db.execute(
                "SELECT dest FROM images WHERE id=? AND action='locked'", (image_id,)).fetchone()
            opened = self._opened()
            if row is None or opened is None:
                return None
            return opened.decrypt(Path(row[0]).read_bytes())

    def is_locked(self, image_id: int) -> bool:
        with self.lock:
            row = self.index.db.execute(
                "SELECT 1 FROM images WHERE id=? AND action='locked'", (image_id,)).fetchone()
        return row is not None

    def lock_photo(self, image_id: int) -> list[str]:
        if not self.vault.exists():
            raise ValueError("Set up the locked folder first.")
        with self.lock:
            res = lock_image(self.dest, self.index, image_id, self.vault)
            self._changed()
        return [str(Path(p).relative_to(self.dest)) if _is_within(Path(p), self.dest) else str(p)
                for p in res["still_unlocked"]]

    def unlock_photo(self, image_id: int) -> dict:
        with self.lock:
            opened = self._opened()
            if opened is None:
                raise PermissionError("The locked folder is closed.")
            item = unlock_image(self.dest, self.index, image_id, opened)
            self._changed()
        return self._public(item)

    # --- people (face groups) ---------------------------------------------------
    def people(self) -> dict:
        with self.lock:
            self._sync()
            face_data.ensure_tables(self.index.db)
            scanned = self.index.db.execute("SELECT COUNT(*) FROM faces_scanned").fetchone()[0]
            people = face_data.list_people(self.index)
        return {"enabled": scanned > 0, "people": people}

    def person(self, person_id: int) -> dict:
        with self.lock:
            row = self.index.db.execute("SELECT id, name FROM people WHERE id=?",
                                        (person_id,)).fetchone()
            if row is None:
                raise KeyError(person_id)
            images = []
            for image_id, face_id in face_data.person_photos(self.index, person_id):
                item = self.index.get(image_id)
                if item:
                    pub = self._public(item)
                    pub["face_id"] = face_id
                    images.append(pub)
            others = [{"id": p["id"], "name": p["name"]} for p in face_data.list_people(self.index)
                      if p["id"] != person_id]
        return {"id": row[0], "name": row[1], "images": images, "others": others}

    def person_action(self, person_id: int, action: str, body: dict) -> None:
        with self.lock:
            if action == "name":
                name = body.get("name")
                if name is not None and not isinstance(name, str):
                    raise ValueError("name must be text")
                face_data.name_person(self.index, person_id, name)
            elif action == "merge":
                into = body.get("into")
                if not isinstance(into, int) or isinstance(into, bool):
                    raise ValueError("into must be a person id")
                face_data.merge_people(self.index, into, person_id)
            else:
                raise ValueError("unknown action")

    def not_this_person(self, face_id: int) -> None:
        with self.lock:
            face_data.not_this_person(self.index, face_id)

    def forget_faces(self) -> int:
        with self.lock:
            return face_data.forget_all(self.index)

    def face_crop(self, face_id: int) -> bytes | None:
        with self.lock:
            face_data.ensure_tables(self.index.db)
            box = face_data.face_box(self.index.db, face_id)
        if box is None:
            return None
        image_id, x, y, w, h = box
        path = self.image_path(image_id)
        if path is None:
            return None
        return display.face(path, (x, y, w, h))

    # --- export -------------------------------------------------------------------
    def export_items(self, query: dict) -> tuple[list[dict], str, bool]:
        """Photos for an export link's filters, a label for the file name, keep_location."""
        get = lambda k: (query.get(k) or [None])[0]
        folder, person, q, year = get("folder"), get("person"), get("q"), get("year")
        filters = find.Filters.from_query(query)
        keep = get("keep_location") == "1"
        person_id = int(person) if person and person.isdigit() else None
        y = int(year) if year and year.isdigit() else None
        with self.lock:
            face_data.ensure_tables(self.index.db)
            if q:
                label = q  # as you typed it
                q = self._in_english(q)[0]
            typed = label if q else None
            items = exporter.select(self.index, [folder] if folder else None, y, person_id,
                                    q[:200] if q else None, self.pictures.clip if self.pictures else None)
            if filters.place or filters.favourite or filters.trip or len(filters.people) > 1:
                allowed = set(find.matching(self.index, filters))
                items = [i for i in items if i["id"] in allowed]
            label = folder or ("Favourites" if filters.favourite else "All photos")
            if filters.place:
                label = next(p for p in filters.place.split("|") if p)
            if filters.trip:
                trip = next((g for g in self._all_trips() if g["id"] == filters.trip), None)
                place = trip and next((v for v in (trip["places"] or [{}])[0].values() if v), None)
                label = (trip and trip["name"]) or place or "Trip"
            if person_id is not None:
                row = self.index.db.execute("SELECT name FROM people WHERE id=?",
                                            (person_id,)).fetchone()
                label = (row[0] if row and row[0] else f"Person {person_id}")
            if q:
                label = f"Search {typed}"
        return items, label, keep

    def export_preview(self, query: dict) -> dict:
        items, label, keep = self.export_items(query)
        info = exporter.preview(items, keep)
        info.pop("left_out", None)  # full paths stay on the server side
        return {**info, "label": label, "keep_location": keep}

    def _sync(self) -> None:
        """(Holding the lock.) If another program, like `localsort watch`, changed
        the library, drop cached results so they're rebuilt."""
        v = self.index.db.execute("PRAGMA data_version").fetchone()[0]
        if v != self._data_version:
            self._data_version = v
            self._changed()

    def _duplicate_groups(self) -> list[dict]:
        # Caller holds the lock.
        if self._groups is None:
            # Shots of one moment have their own screen, which knows what to look for.
            shots = [set(m) for m in self._same_moment()]
            self._groups = [g for g in find_groups(self.index, self.similarity) if g["kind"] == "exact"
                            or not any({i["id"] for i in g["items"]} <= m for m in shots)]
        return self._groups

    # --- best shot ------------------------------------------------------------
    def _same_moment(self) -> list[list[int]]:
        # Caller holds the lock.
        if self._moments is None:
            self._moments = bestshot.moments(self.index)
        return self._moments

    def best_shots(self) -> dict:
        """Shots of the same moment, the one to keep, and why. `left`: photos still being looked at."""
        with self.lock:
            self._sync()
            groups = [[i for i in map(self.index.get, ids) if i and Path(i["dest"]).is_file()]
                      for ids in self._same_moment()]
        groups = [g for g in groups if len(g) > 1]
        todo = [(i["id"], i["dest"]) for g in groups for i in g
                if (i["judged"] or {}).get("v") != bestshot.VERSION and i["id"] not in self._unjudged]
        if todo and not self._judging:
            self._judging = True
            threading.Thread(target=self._judge, args=(todo,), daemon=True).start()
        out, waiting = [], {i for i, _ in todo}
        for g in groups:
            if any(i["id"] in waiting for i in g):
                continue  # no suggestion before all its photos were looked at
            keep, notes = bestshot.rank(g)
            out.append({"kind": "moment", "keep": keep, "notes": notes, "images": [self._public(i) for i in g]})
        out.sort(key=lambda g: g["images"][0]["taken"] or "", reverse=True)
        return {"groups": out, "left": len(todo)}

    def _judge(self, todo: list[tuple[int, str]]) -> None:
        try:
            for image_id, path in todo:
                try:
                    bestshot.judge(self.index, image_id, path, self.lock)
                except sqlite3.Error:
                    return  # the library was closed meanwhile; it continues next time
                except Exception:
                    self._unjudged.add(image_id)  # missing or damaged
        finally:
            self._judging = False

    # --- data --------------------------------------------------------------
    def summary(self) -> dict:
        with self.lock:
            self._sync()
            counts = self.index.category_counts()
            groups = self._duplicate_groups()
            shots = len(self._same_moment())
            blurry = len(self.index.blurry(self.blur_threshold))
            trashed = self.index.trashed()
            own = self.index.folders()
            new_folders = self.index.new_folders()
            also = self.index.also_counts()
            mains = self._main_totals(counts)
            favourites = self.index.db.execute(
                "SELECT COUNT(*) FROM images WHERE favourite=1 AND action IN ('copied','moved')").fetchone()[0]
        total = sum(c["total"] for c in counts.values())  # each photo once
        for name, n in also.items():
            counts.setdefault(name, {"total": 0, "unreviewed": 0})["total"] += n
        names = sorted((set(self.categories) | set(counts) | set(own)) - {REVIEW_FOLDER})
        todo = sum(c["unreviewed"] for c in counts.values())
        return {
            "dest": str(self.dest),
            "counts": counts,
            "mains": mains,
            "categories": names,
            "new_folders": sorted(new_folders),
            "review_folder": REVIEW_FOLDER,
            "total": total,
            "unreviewed": todo,
            "duplicates": {
                "groups": len(groups),
                "extras": sum(len(g["items"]) - 1 for g in groups),
                "reclaimable": reclaimable_bytes(groups),
            },
            "blurry": blurry,
            "favourites": favourites,
            "best_shots": shots,
            "trash": {"count": len(trashed), "bytes": sum(t.get("size") or 0 for t in trashed)},
            "locked": self.vault_status(),
            "people": self._people_count(),
        }

    def _main_totals(self, counts: dict) -> dict[str, int]:
        """(Holding the lock.) Photos in each main folder, each counted once even
        when it's listed in two of its subfolders."""
        out: dict[str, int] = {}
        for name, c in counts.items():
            main = name.split("/", 1)[0]
            out[main] = out.get(main, 0) + c["total"]
        extra = set()
        for image_id, name in self.index.also_pairs():
            item = self.index.db.execute(
                "SELECT category FROM images WHERE id=? AND action IN ('copied','moved')", (image_id,)).fetchone()
            main = name.split("/", 1)[0]
            if item and item[0].split("/", 1)[0] != main:
                extra.add((image_id, main))
        for _, main in extra:
            out[main] = out.get(main, 0) + 1
        return out

    def also(self, image_id: int, category, on: bool, undo: bool = False) -> dict:
        """List a photo in one more folder, or take it out of it. The file stays put."""
        if not isinstance(category, str):
            raise ValueError("category must be text")
        name = safe_category_name(category)
        with self.lock:
            item = self.index.get(image_id)
            if item is None:
                raise KeyError(image_id)
            if item["action"] not in ("copied", "moved"):
                raise ValueError("This photo isn't in the library any more.")
            if on and item["category"] == REVIEW_FOLDER:
                raise ValueError("Choose its main folder first.")
            self.index.set_also(image_id, name, on, undo)
            if on and name not in self.categories and name not in self.index.folders():
                self.index.add_folder(name, [name.split("/")[-1].lower()], "yours")
                self.index.commit()
            self._changed()
            return self._public(self.index.get(image_id))

    # --- made with AI? ----------------------------------------------------------
    def ai_photos(self) -> dict:
        """What the check found: photos that say they're AI-made, or look it."""
        with self.lock:
            self._sync()
            answers = aidetect.stored(self.index)
            left = len(aidetect.unchecked(self.index))
            found = [self._public(item) for i, a in answers.items()
                     if a["verdict"] in ("made", "edited", "likely", "maybe") and (item := self.index.get(i))]
        order = {"made": 0, "edited": 1, "likely": 2, "maybe": 3}
        found.sort(key=lambda p: (order[p["ai"]["verdict"]], -(p["ai"]["score"] or 0)))
        return {"checked": len(answers), "left": left, "images": found,
                "ready": aidetect.model_installed()}

    def ai_check(self, image_id: int) -> dict:
        path = self.image_path(image_id)
        if path is None or self.is_locked(image_id):
            raise FileNotFoundError("This photo is no longer in the library.")
        score, mark = aidetect.check(Path(path), aidetect.shared())
        with self.lock:
            aidetect.store(self.index, image_id, score, mark)
            self.index.commit()
            return self._public(self.index.get(image_id))

    def _people_count(self) -> int:
        with self.lock:
            face_data.ensure_tables(self.index.db)
            return len(face_data.list_people(self.index))

    def library(self) -> dict:
        """The home screen: each main folder, its subfolders and a few cover photos.

        Private folders (Documents, Screenshots, the unsure pile) get no covers,
        so opening LocalSort never puts a passport on the screen."""
        with self.lock:
            self._sync()
            rows = self.index.db.execute(
                "SELECT id, category, confidence, reviewed, sharpness, blur_ok, width, height"
                " FROM images WHERE action IN ('copied','moved')").fetchall()
            also: dict[int, list[str]] = {}
            for image_id, name in self.index.also_pairs():
                also.setdefault(image_id, []).append(name)
        folders: dict[str, dict] = {}
        for image_id, cat, conf, reviewed, sharp, blur_ok, w, h in rows:
            main, _, sub = cat.partition("/")
            f = folders.setdefault(main, {"name": main, "total": 0, "unreviewed": 0,
                                          "subs": {}, "best": []})
            f["total"] += 1
            f["unreviewed"] += not reviewed
            if sub:
                f["subs"][sub] = f["subs"].get(sub, 0) + 1
            listed = {main}
            for name in also.get(image_id, ()):  # also listed in another folder
                m2, _, s2 = name.partition("/")
                g = folders.setdefault(m2, {"name": m2, "total": 0, "unreviewed": 0,
                                            "subs": {}, "best": []})
                g["total"] += m2 not in listed
                listed.add(m2)
                if s2:
                    g["subs"][s2] = g["subs"].get(s2, 0) + 1
            if main == REVIEW_FOLDER or is_sensitive(main) or main in OCR_CATEGORIES:
                continue
            if sharp is not None and sharp < self.blur_threshold and not blur_ok:
                continue
            big = min(w or 0, h or 0) >= 600
            f["best"].append(((big, bool(reviewed), conf or 0.0), sub, image_id))
        out = []
        for f in folders.values():
            covers, seen = [], set()
            ranked = sorted(f.pop("best"), reverse=True)
            for fresh_sub in (True, False):  # variety first: one from each subfolder
                for _, sub, image_id in ranked:
                    if len(covers) < 3 and image_id not in covers and (sub not in seen) == fresh_sub:
                        covers.append(image_id)
                        seen.add(sub)
            subs = sorted(f.pop("subs").items(), key=lambda kv: (-kv[1], kv[0]))
            out.append({**f, "covers": covers, "subs": [{"name": k, "total": n} for k, n in subs]})
        out.sort(key=lambda f: (f["name"] == REVIEW_FOLDER, -f["total"], f["name"]))
        return {"folders": out}

    QUICK_AT_ONCE = 30

    def quick(self, skip: list[int] = (), count_only: bool = False) -> dict:
        """Unchecked photos in groups that look alike, for confirming a group at a time.

        `skip` are photos the screen already shows, or that were set aside."""
        with self.lock:
            self._sync()
            groups = quick.find(self.index, skip=set(skip))
            photos = sum(len(g["items"]) for g in groups)
            now = [] if count_only else groups[:self.QUICK_AT_ONCE]
            quick.mark_doubtful(self.index, now)
        return {"total": len(groups), "photos": photos, "groups": [
            {"category": g["category"], "choices": g["choices"], "doubtful": g["doubtful"],
             "images": [self._public(i) for i in g["items"]]} for g in now]}

    BATCH_ACTIONS = ("file", "trash", "restore", "sharp", "lock", "undo", "favourite", "unfavourite")

    def batch(self, body: dict) -> dict:
        """Do one thing to many photos. One that fails doesn't stop the others.

        file {category?}: keep where they are, or move them. The answer's
        `before` puts them back with undo {items}."""
        action, category = body.get("action"), body.get("category")
        if action not in self.BATCH_ACTIONS or not (category is None or isinstance(category, str)):
            raise ValueError("unknown action")
        items = body.get("items") if action == "undo" else [{"id": i} for i in body.get("ids") or []]
        if not isinstance(items, list) or not items or not all(
                isinstance(i, dict) and type(i.get("id")) is int for i in items):
            raise ValueError("Choose some photos first.")
        done, failed, before, unread = [], [], [], []
        for it in items:
            image_id = it["id"]
            try:
                with self.lock:
                    old = self.index.get(image_id)
                if old is None:
                    raise FileNotFoundError("This photo is no longer in the library.")
                if action == "file":
                    if category is None and old["category"] == REVIEW_FOLDER:
                        raise ValueError("Choose a folder for it first.")
                    new = self.review(image_id, category, read_text=False)
                    before.append({"id": image_id, "category": old["category"],
                                   "reviewed": old["reviewed"], "corrected_from": old["corrected_from"]})
                    if not old["ocr_done"] and new["category"] in OCR_CATEGORIES:
                        unread.append(image_id)
                elif action == "undo":
                    self.undo_review(image_id, it)
                elif action == "lock":
                    self.lock_photo(image_id)
                elif action in ("favourite", "unfavourite"):
                    if old["favourite"] == (action == "favourite"):
                        continue  # nothing to change, so nothing to undo
                    self.favourite(image_id, action == "favourite")
                else:
                    self.act(image_id, action)
                done.append(image_id)
            except Exception as e:
                failed.append({"id": image_id, "error": str(e) or "Something went wrong."})
        if unread:
            threading.Thread(target=self._read_later, args=(unread,), daemon=True).start()
        return {"done": done, "failed": failed, "before": before}

    def _read_later(self, ids: list[int]) -> None:
        for image_id in ids:
            with self.lock:
                item = self.index.get(image_id)
                if item:
                    self._read_text_if_needed(item)

    def duplicates(self) -> list[dict]:
        with self.lock:
            self._sync()
            groups = self._duplicate_groups()
        return [
            {"kind": g["kind"], "keep": g["keep"], "images": [self._public(i) for i in g["items"]]}
            for g in groups
        ]

    def blurry(self) -> list[dict]:
        with self.lock:
            items = self.index.blurry(self.blur_threshold)
        return [self._public(i) for i in items]

    def trash(self) -> list[dict]:
        with self.lock:
            items = self.index.trashed()
        return [self._public(i) for i in items]

    def act(self, image_id: int, action: str) -> dict:
        """trash | restore | sharp (keep a 'possibly blurry' photo)."""
        with self.lock:
            if action == "trash":
                item = trash_image(self.dest, self.index, image_id)
            elif action == "restore":
                item = restore_image(self.dest, self.index, image_id)
            elif action == "sharp":
                item = mark_sharp(self.index, image_id)
            else:
                raise ValueError("unknown action")
            self._changed()
        return self._public(item)

    def resolve_duplicates(self, keep: list[int], remove: list[int]) -> None:
        """Trash `remove`. If you kept several, they stop being flagged as duplicates."""
        if not keep:
            raise ValueError("Keep at least one photo from the group.")
        if set(keep) & set(remove):
            raise ValueError("A photo can't be both kept and removed.")
        with self.lock:
            try:
                for image_id in remove:
                    trash_image(self.dest, self.index, image_id)
                if len(keep) > 1:
                    self.index.mark_not_duplicates(keep)
            finally:
                self._changed()

    def not_duplicates(self, ids: list[int]) -> None:
        with self.lock:
            self.index.mark_not_duplicates(ids)
            self._changed()

    def images(self, view: str, category: str | None) -> list[dict]:
        with self.lock:
            if view == "todo":
                items = self.index.list_images(unreviewed_only=True)
            elif view == "favourites":
                items = self.index.list_images(favourites=True)
            elif view == "category" and category:
                items = self.index.list_images(category=category, also=True)
            else:
                items = self.index.list_images()
        return [self._public(i) for i in items]

    def some(self, ids: list[int]) -> list[dict]:
        """These photos, in this order; ones no longer in the library are left out."""
        with self.lock:
            items = [self.index.get(i) for i in ids[:5000]]
        return [self._public(i) for i in items if i and i["action"] in ("copied", "moved")]

    # --- favourites, turning and cropping -------------------------------------
    def favourite(self, image_id: int, on: bool) -> dict:
        with self.lock:
            return self._public(self.index.set_favourite(image_id, on))

    def edit(self, image_id: int, change: dict | None) -> tuple[dict, dict | None]:
        """Turn or crop a photo (None: the original again). (photo, the edit before)."""
        with self.lock:
            old = self.index.get(image_id)
            item = edit.apply(self.dest, self.index, image_id, change, self.embedder)
            self._changed()
            return self._public(item), old["edited"]

    def find_faces(self, image_id: int) -> list[list[float]]:
        """Where the faces are, for hiding them: [x, y, w, h] in fractions of the photo as
        it was turned, before cropping."""
        with self.lock:
            item = self.index.get(image_id)
        path = self.original_path(image_id)  # takes the lock itself
        if item is None or path is None:
            raise KeyError(image_id)
        if not face_data.models_installed():
            raise ValueError("Download face grouping first.")
        with Image.open(path) as im:
            boxes = [f["box"] for f in face_data.FaceEngine().faces(im)]
        turned = {"turn": (item["edited"] or {}).get("turn", 0), "crop": None}
        out = []
        for b in boxes:
            x, y, w, h = edit.map_box(b, None, turned)
            x, y, w, h = x - w * 0.12, y - h * 0.12, w * 1.24, h * 1.24  # hair and chin too
            x0, y0 = max(0.0, x), max(0.0, y)
            out.append([round(v, 4) for v in (x0, y0, min(1.0, x + w) - x0, min(1.0, y + h) - y0)])
        return out

    # --- when and where, corrected by you --------------------------------------
    def when_where(self, body: dict) -> dict:
        """{ids, day?: "2019-05-04", shift?: minutes, place?: [lat, lon] | "none"} ->
        {changed, undo}; {undo} puts things back."""
        with self.lock:
            if "undo" in body:
                before = self._when_undo.pop(str(body["undo"]), None)
                if before is None:
                    raise ValueError("This can't be undone any more.")
                self.index.put_back(before)
                self._changed()
                return {"changed": len(before), **self._one(before)}
            ids, day, shift, place = body.get("ids"), body.get("day"), body.get("shift"), body.get("place")
            if not isinstance(ids, list) or not ids or not all(type(i) is int for i in ids):
                raise ValueError("ids must be a list of photo ids")
            if day is not None:
                try:
                    good = isinstance(day, str) and 1826 <= datetime.strptime(day, "%Y-%m-%d").year <= 2100
                except ValueError:
                    good = False
                if not good:
                    raise ValueError("Choose a date first.")
            if shift is not None and (type(shift) is not int or abs(shift) > 60 * 24 * 366 * 60):
                raise ValueError("That moves the date too far.")
            at = None
            if isinstance(place, list):
                if len(place) != 2 or not all(type(v) in (int, float) for v in place) or not (
                        -90 <= place[0] <= 90 and -180 <= place[1] <= 180):
                    raise ValueError("bad place")
                at = (float(place[0]), float(place[1]))
            elif place not in (None, "none"):
                raise ValueError("bad place")
            before = self.index.set_by_hand(ids[:20000], day, shift, at, place == "none")
            self._changed()
            key = secrets.token_hex(8)
            self._when_undo[key] = before
            while len(self._when_undo) > 50:
                self._when_undo.pop(next(iter(self._when_undo)))
            return {"changed": len(before), "undo": key, **self._one(before)}

    def _one(self, before: list[list]) -> dict:
        """A single photo as it is now, so an open viewer can show it."""
        return {"image": self._public(self.index.get(before[0][0]))} if len(before) == 1 else {}

    def _names(self) -> list[str]:
        """People and places in this library, to recognise them in Hindi and Gujarati letters."""
        o = find.options(self.index)
        return [p["name"] for p in o["people"]] + [n for p in o["places"] for n in (p["town"] or p["region"] or p["country"],)]

    def _in_english(self, query: str) -> tuple[str, list[str]]:
        # Caller holds the lock. Reading the names takes a moment: only when it's needed.
        return words.english(query, self._names() if words.has_indic(query) else ())

    # --- trips and events -------------------------------------------------------
    def _all_trips(self) -> list[dict]:
        # Caller holds the lock.
        if self._trips is None:
            self._trips = trips.all_groups(self.index)
        return self._trips

    def trips(self) -> dict:
        """Every trip and event with a few photos that show it. Private photos are never those."""
        with self.lock:
            self._sync()
            groups = self._all_trips()
            waiting = len(self.index.undated())
            looks = {i: (self._private(cat, sharp, ok), fav) for i, cat, sharp, ok, fav in self.index.db.execute(
                "SELECT id, category, sharpness, blur_ok, favourite FROM images"
                " WHERE action IN ('copied','moved')")}
        if waiting:
            self._read_dates_and_places()
        out = []
        for g in groups:
            open_ = [i for i in g["ids"] if i in looks and not looks[i][0]]
            covers = [i for i in open_ if looks[i][1]][:4]  # the ones you love, then spread over time
            rest = [i for i in open_ if i not in covers]
            need = min(4 - len(covers), len(rest))
            covers += [rest[int((k + 0.5) * len(rest) / need)] for k in range(need)]
            out.append({**{k: v for k, v in g.items() if k != "ids"}, "photos": len(g["ids"]),
                        "covers": sorted(covers, key=g["ids"].index)})
        return {"trips": out, "waiting": waiting}

    def trip(self, trip_id: str) -> dict:
        with self.lock:
            self._sync()
            group = next((g for g in self._all_trips() if g["id"] == trip_id), None)
            if group is None:
                raise KeyError(trip_id)
            return {"trip": {**{k: v for k, v in group.items() if k != "ids"}, "photos": len(group["ids"])},
                    "images": [self._public(i) for i in map(self.index.get, group["ids"]) if i]}

    def change_trip(self, body: dict) -> dict:
        """{what, trips, name?, photos?} -> {id, undo}; {undo} puts things back."""
        with self.lock:
            if "undo" in body:
                before = self._trip_undo.pop(str(body["undo"]), None)
                if before is None:
                    raise ValueError("This can't be undone any more.")
                trips.put_back(self.index, before)
                self._trips = None
                return {}
            ids, photos, name = body.get("trips"), body.get("photos") or [], body.get("name")
            if (not isinstance(ids, list) or not all(isinstance(i, str) for i in ids)
                    or not isinstance(photos, list) or not all(type(i) is int for i in photos)
                    or not (name is None or isinstance(name, str))):
                raise ValueError("bad request")
            before = trips.snapshot(self.index)
            trip_id = trips.change(self.index, str(body.get("what")), ids, name, photos)
            self._trips = None
            key = secrets.token_hex(8)
            self._trip_undo[key] = before
            while len(self._trip_undo) > 50:
                self._trip_undo.pop(next(iter(self._trip_undo)))
            return {"id": trip_id, "undo": key}

    # --- map and timeline ---------------------------------------------------
    def _private(self, category: str, sharp, blur_ok) -> bool:
        """Never shown as a cover: documents, screenshots, unsure and blurry photos."""
        main = category.split("/", 1)[0]
        return (main == REVIEW_FOLDER or is_sensitive(main) or main in OCR_CATEGORIES
                or (sharp is not None and sharp < self.blur_threshold and not blur_ok))

    def moments(self) -> dict:
        """When and where every photo was taken, in a compact form.

        photos: [id, date, date is a guess, private, main folder no., place no. or
        -1, lat, lon]. Private photos (Documents, Screenshots, unsure) are never
        used as a cover."""
        with self.lock:
            self._sync()
            rows = self.index.db.execute(
                "SELECT id, taken, dated, category, lat, lon, sharpness, blur_ok FROM images"
                " WHERE action IN ('copied','moved') ORDER BY taken, id").fetchall()
            waiting = len(self.index.undated())
        if waiting:
            self._read_dates_and_places()
        photos, places, mains = [], {}, {}
        for image_id, taken, dated, cat, lat, lon, sharp, blur_ok in rows:
            main = cat.split("/", 1)[0]
            private = self._private(cat, sharp, blur_ok)
            place = -1
            if lat is not None and lon is not None:
                n = name_of(lat, lon)
                place = places.setdefault((n["town"], n["region"], n["country"]), len(places))
            photos.append([image_id, (taken or "")[:16], int(dated == "file"), int(private),
                           mains.setdefault(main, len(mains)), place, lat, lon])
        return {"photos": photos, "mains": list(mains), "waiting": waiting,
                "places": [dict(zip(("town", "region", "country"), k)) for k in places]}

    def _read_dates_and_places(self) -> None:
        """Libraries sorted before v0.16: read them from the photos, in the background."""
        with self.lock:
            if self._dating:
                return
            self._dating = True
            todo = self.index.undated()

        def work():
            try:
                for n, (image_id, path) in enumerate(todo, 1):
                    when, how, at = None, "file", None
                    try:
                        with Image.open(path) as im:
                            when, how = date_taken(Path(path), im)
                            at = position(im)
                    except Exception:
                        pass  # missing or damaged: keep the date it has
                    with self.lock:
                        self.index.set_when_where(image_id, when if how != "file" else None, how, at)
                        if n % 50 == 0 or n == len(todo):
                            self.index.commit()
            except sqlite3.Error:
                pass  # the library was closed meanwhile; it continues next time
            finally:
                self._dating = False

        threading.Thread(target=work, daemon=True).start()

    def _public(self, item: dict) -> dict:
        path = Path(item["dest"])
        top = sorted(item["scores"].items(), key=lambda kv: -kv[1])[:3]
        return {
            "id": item["id"],
            "name": path.name,
            "folder": str(path.parent.relative_to(self.dest)) if _is_within(path, self.dest) else "",
            "category": item["category"],
            "confidence": item["confidence"],
            "top": [{"category": c, "score": s} for c, s in top],
            # Every category's score, best first: the decision panel shows them all.
            "scores": [{"category": c, "score": s}
                       for c, s in sorted(item["scores"].items(), key=lambda kv: -kv[1])],
            "taken": item["taken"],
            "reviewed": item["reviewed"],
            "corrected_from": item["corrected_from"],
            "learned": item["learned"],
            "sensitive": item["sensitive"],
            "missing": not path.is_file(),
            "width": item.get("width"),
            "height": item.get("height"),
            "size": item.get("size"),
            "sharpness": item.get("sharpness"),
            "blurry": (item.get("sharpness") is not None and not item.get("blur_ok")
                       and item["sharpness"] < self.blur_threshold),
            "trashed": item.get("action") == "trashed",
            "has_text": item.get("has_text", False),
            "filed_by_text": item.get("filed_by_text", False),
            "no_text": item.get("no_text", False),
            "together": item.get("together", False),
            "also": item.get("also", []),
            "favourite": item.get("favourite", False),
            "edited": item.get("edited"),
            "ai": aidetect.of(item),
        }

    def search(self, query: str, filters: find.Filters | None = None, read: bool = False) -> dict:
        """Text matches first, then photos that look like the words, then weaker guesses.

        `read`: names, places and years among the words become filters."""
        with self.lock:
            self._sync()
            face_data.ensure_tables(self.index.db)
            typed = query
            query, unknown = self._in_english(query)
            asked, only, people = query, None, None
            if read and not filters:
                filters, query = find.read(self.index, query)
                if filters and not find.matching(self.index, filters):
                    filters, query = None, asked  # nothing fits: they were just words
                elif filters and filters.people and not query:
                    people = [p for p in face_data.list_people(self.index) if p["id"] in filters.people]
            if filters:
                ids = find.matching(self.index, filters)
                only = set(ids)
            extra = {"filters": filters.public() if filters else None, "words": query,
                     # What it was read as, when you didn't type English.
                     "english": query if asked != typed else None, "unknown": unknown,
                     "picture_search": self.pictures is not None}
            if filters and not query:
                return {"text": [], "maybe": [], "people": people or [], **extra,
                        "pictures": [{**self._public(i), "why": "filter"} for i in map(self.index.get, ids) if i]}
            text_hits = []
            limit = 300 if only is None else 100_000
            hits = self.index.search(query, limit=limit)
            if asked != typed:  # the words as you typed them can be in a file name or a photo too
                hits = self.index.search(typed, limit=limit) + hits
            seen: set[int] = set()
            for item, found in hits:
                if item["id"] in seen or (only is not None and item["id"] not in only):
                    continue
                seen.add(item["id"])
                pub = self._public(item)
                pub["snippet"] = snippet(self.index.text(item["id"]) or "", found)
                pub["why"] = "text"
                text_hits.append(pub)
            shown = {h["id"] for h in text_hits}
            people = [] if filters else (face_data.people_named(self.index, query)
                                         or (face_data.people_named(self.index, typed) if asked != typed else []))
            # A name you gave someone: show them, not photos that merely "look like"
            # the name (the picture model would guess at strangers).
            matches, maybe = (self.pictures.search(self.index, query, only=only)
                              if self.pictures and not people else ([], []))

            def pics(pairs, why):
                out = []
                for image_id, score in pairs:
                    item = self.index.get(image_id)
                    if item and image_id not in shown:
                        pub = self._public(item)
                        pub["why"], pub["score"] = why, score
                        out.append(pub)
                return out

            return {
                "text": text_hits,
                "pictures": pics(matches, "looks"),
                "maybe": pics(maybe, "maybe"),
                "people": people,
                **extra,
            }

    def filter_options(self) -> dict:
        with self.lock:
            self._sync()
            face_data.ensure_tables(self.index.db)
            return find.options(self.index)

    def text(self, image_id: int) -> str | None:
        if self.is_locked(image_id):
            got = self.locked_bytes(image_id)
            if got is None:
                raise PermissionError("The locked folder is closed.")
            return got[0].get("ocr_text") or ""
        with self.lock:
            if self.index.get(image_id) is None:
                return None
            return self.index.text(image_id) or ""

    def _read_text_if_needed(self, item: dict) -> None:
        """A photo you just filed under Documents/Screenshots gets its text read."""
        if item["ocr_done"] or item["category"] not in OCR_CATEGORIES:
            return
        reader = get_reader()
        if reader is None:
            return
        try:
            with Image.open(item["dest"]) as im:
                self.index.set_text(item["id"], reader.read(im))
            self.index.commit()
        except Exception:
            pass  # searchable text is a bonus; never block a review on it

    def review(self, image_id: int, category: str | None, read_text: bool = True) -> dict:
        with self.lock:
            item = self.index.get(image_id)
            if item is None:
                raise KeyError(image_id)
            # Older sorts didn't store a fingerprint; make one now so the sorter
            # can learn from this review.
            if not item["has_embedding"] and self.embedder is not None:
                try:
                    with Image.open(item["dest"]) as im:
                        self.index.set_embedding(image_id, self.embedder(im))
                except Exception:
                    pass  # learning is a bonus; never block a review on it
            updated = review_image(self.dest, self.index, image_id, category)
            name = updated["category"]
            if name not in self.categories and name not in self.index.folders():
                # A folder you made: later sorts file matching photos there too.
                self.index.add_folder(name, [name.split("/")[-1].lower()], "yours")
                self.index.commit()
            if read_text:
                self._read_text_if_needed(updated)
                updated = self.index.get(image_id)
            self._changed()
        if category and category not in self.categories:
            self.categories.append(category)
        return self._public(updated)

    def undo_review(self, image_id: int, before: dict) -> dict:
        from .organizer import undo_review

        category = before.get("category")
        corrected = before.get("corrected_from")
        if not isinstance(category, str) or (corrected is not None and not isinstance(corrected, str)):
            raise ValueError("bad undo request")
        suggested, together = before.get("suggested"), before.get("together")
        if suggested is not None:
            if not isinstance(suggested, list) or not all(isinstance(c, str) for c in suggested):
                raise ValueError("bad undo request")
            suggested = [safe_category_name(c) for c in suggested]
        with self.lock:
            item = undo_review(self.dest, self.index, image_id, category,
                               bool(before.get("reviewed")), corrected,
                               None if together is None else bool(together), suggested)
            self._changed()
        return self._public(item)

    def original_path(self, image_id: int) -> Path | None:
        """The photo before it was turned or cropped."""
        with self.lock:
            item = self.index.get(image_id)
            if item and item["edited"] and item["action"] in ("copied", "moved"):
                return edit.original_of(self.dest, image_id)
        return self.image_path(image_id)

    def image_path(self, image_id: int) -> Path | None:
        with self.lock:
            item = self.index.get(image_id)
        if not item:
            return None
        p = Path(item["dest"])
        # Only ever serve files inside the destination folder.
        return p if p.is_file() and _is_within(p, self.dest) else None

    def thumbnail(self, image_id: int, size: int | None = None) -> bytes | None:
        side = display.snap(size)
        if self.is_locked(image_id):
            key = (image_id, side)
            with self.lock:
                if self._opened() is not None and (hit := self._locked_thumbs.get(key)):
                    return hit
            got = self.locked_bytes(image_id)
            if got is None:
                raise PermissionError("The locked folder is closed.")
            data = display.thumbnail(io.BytesIO(got[1]), side)
            with self.lock:
                if self._opened() is not None:
                    self._locked_thumbs.put(key, data)  # memory only
            return data
        p = self.image_path(image_id)
        if p is None:
            return None
        st = p.stat()  # a photo edited in another program gets a new thumbnail
        key = (image_id, side, st.st_mtime_ns, st.st_size)
        data = self._thumbs.get(key)
        if data is None:
            data = display.thumbnail(p, side)
            self._thumbs.put(key, data)
        return data


def make_handler(app: ReviewApp, port_ref: dict, control=None):
    class Handler(BaseHTTPRequestHandler):
        server_version = "LocalSort"
        sys_version = ""

        def log_message(self, *args):  # keep file names out of the terminal log
            pass

        # --- helpers ---
        def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in {**SECURITY_HEADERS, **(extra or {})}.items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _send_zip(self, query):
            import re

            items, label, keep = app.export_items(query)
            if not keep:
                left = set(exporter.preview(items, False)["left_out"])
                items = [i for i in items if i["dest"] not in left]
            safe = re.sub(r"[^A-Za-z0-9 ._-]+", "", label).strip()[:60] or "photos"
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", f'attachment; filename="LocalSort - {safe}.zip"')
            for k, v in SECURITY_HEADERS.items():
                self.send_header(k, v)
            self.send_header("Connection", "close")
            self.end_headers()
            if self.command == "HEAD":
                return
            # Built while it's sent: no temporary copy of your photos is written anywhere.
            exporter.write_zip(items, app.dest, self.wfile, keep_location=keep)
            self.close_connection = True

        def _json(self, code: int, obj):
            self._send(code, json.dumps(obj).encode(), "application/json")

        def _error(self, code: int, msg: str):
            self._json(code, {"error": msg})

        def _route(self) -> tuple[str, dict] | None:
            host = (self.headers.get("Host") or "").lower()
            if host not in (f"127.0.0.1:{port_ref['port']}", f"localhost:{port_ref['port']}"):
                self._send(421, b"Wrong host", "text/plain")
                return None
            url = urlparse(self.path)
            parts = url.path.split("/", 2)  # ['', token, rest]
            if len(parts) < 2 or not secrets.compare_digest(parts[1], app.token):
                self._send(404, b"Not found", "text/plain")
                return None
            if len(parts) == 2:  # /token -> /token/ so relative URLs work
                self._send(308, b"", "text/plain", {"Location": f"/{app.token}/"})
                return None
            return parts[2], parse_qs(url.query)

        # --- GET ---
        def do_GET(self):
            routed = self._route()
            if routed is None:
                return
            rest, query = routed
            try:
                if rest == "" or (WEB_PATH.match(rest) and Path(rest).suffix in CONTENT_TYPES):
                    name = rest or "index.html"
                    f = resources.files("localsort").joinpath("web", *name.split("/"))
                    if not f.is_file():
                        return self._error(404, "not found")
                    return self._send(200, f.read_bytes(), CONTENT_TYPES[Path(name).suffix])
                if rest.startswith("api/app/"):
                    if control is None:
                        return self._error(404, "not found")
                    return self._json(200, control.get(rest[8:], query))
                if rest == "api/summary":
                    return self._json(200, app.summary())
                if rest == "api/library":
                    return self._json(200, app.library())
                if rest == "api/moments":
                    return self._json(200, app.moments())
                if rest == "api/ai":
                    return self._json(200, app.ai_photos())
                if rest == "api/world":  # the map: part of LocalSort, not fetched from anywhere
                    data = resources.files("localsort").joinpath("data", "world.json.gz").read_bytes()
                    return self._send(200, data, "application/json", {"Content-Encoding": "gzip"})
                if rest == "api/quick":  # how many there are; POST gets the groups
                    return self._json(200, app.quick(count_only=True))
                if rest == "api/search":
                    q = (query.get("q") or [""])[0][:200]
                    return self._json(200, {"query": q, **app.search(
                        q, find.Filters.from_query(query), read=(query.get("read") or [""])[0] == "1")})
                if rest == "api/filters":
                    return self._json(200, app.filter_options())
                if rest == "api/places":
                    return self._json(200, {"places": find_places((query.get("q") or [""])[0][:80])})
                if rest == "api/trips":
                    return self._json(200, app.trips())
                if rest == "api/trip":
                    return self._json(200, app.trip((query.get("id") or [""])[0]))
                parts = rest.split("/")
                if len(parts) == 4 and parts[:2] == ["api", "images"] and parts[2].isdigit() \
                        and parts[3] == "text":
                    text = app.text(int(parts[2]))
                    if text is None:
                        return self._error(404, "no such image")
                    return self._json(200, {"text": text})
                if rest == "api/export-preview":
                    return self._json(200, app.export_preview(query))
                if rest == "export.zip":
                    return self._send_zip(query)
                if rest == "api/people":
                    return self._json(200, app.people())
                if len(parts) == 3 and parts[:2] == ["api", "people"] and parts[2].isdigit():
                    return self._json(200, app.person(int(parts[2])))
                if rest.startswith("face/") and rest[5:].isdigit():
                    data = app.face_crop(int(rest[5:]))
                    if data is None:
                        return self._error(404, "face not found")
                    return self._send(200, data, "image/jpeg")
                if rest == "api/locked":
                    return self._json(200, {**app.locked_list(), **app.vault_status()})
                if rest == "api/best-shots":
                    return self._json(200, app.best_shots())
                if rest == "api/duplicates":
                    return self._json(200, {"groups": app.duplicates()})
                if rest == "api/blurry":
                    return self._json(200, {"images": app.blurry()})
                if rest == "api/trash":
                    return self._json(200, {"images": app.trash()})
                if rest == "api/images":
                    view = (query.get("view") or ["todo"])[0]
                    cat = (query.get("category") or [None])[0]
                    return self._json(200, {"images": app.images(view, cat)})
                if rest.startswith("thumb/") or rest.startswith("image/"):
                    kind, _, raw_id = rest.partition("/")
                    if not raw_id.isdigit():
                        return self._error(404, "not found")
                    if kind == "thumb":
                        size = (query.get("s") or [""])[0]
                        data = app.thumbnail(int(raw_id), int(size) if size.isdigit() else None)
                        if data is None:
                            return self._error(404, "image missing")
                        return self._send(200, data, "image/jpeg")
                    if app.is_locked(int(raw_id)):
                        got = app.locked_bytes(int(raw_id))
                        if got is None:
                            return self._error(403, "The locked folder is closed.")
                        src = io.BytesIO(got[1])
                    else:
                        first = (query.get("original") or [""])[0] == "1"
                        src = app.original_path(int(raw_id)) if first else app.image_path(int(raw_id))
                        if src is None:
                            return self._error(404, "image missing")
                    data, ctype = display.picture(src, full=(query.get("full") or [""])[0] == "1")
                    return self._send(200, data, ctype)
                return self._error(404, "not found")
            except NoLibrary as e:
                return self._error(409, str(e))
            except KeyError:
                return self._error(404, "not found")
            except PermissionError as e:
                return self._error(403, str(e))
            except Exception as e:
                return self._error(500, str(e))

        do_HEAD = do_GET

        # --- POST ---
        def do_POST(self):
            routed = self._route()
            if routed is None:
                return
            rest, _ = routed
            if self.headers.get(CSRF_HEADER) != "1":
                return self._error(403, "missing header")
            origin = self.headers.get("Origin")
            if origin and origin not in (
                f"http://127.0.0.1:{port_ref['port']}", f"http://localhost:{port_ref['port']}"
            ):
                return self._error(403, "bad origin")
            try:
                # api/ai/check: the picture itself. It's looked at in memory and not kept.
                if rest == "api/ai/check":
                    length = int(self.headers.get("Content-Length") or 0)
                    if length > aidetect.MAX_BYTES:
                        return self._error(413, "This picture is too big to check.")
                    data = self.rfile.read(length)
                    try:
                        return self._json(200, aidetect.answer(*aidetect.check(data, aidetect.shared())))
                    except (UnidentifiedImageError, Image.DecompressionBombError):
                        return self._error(400, "LocalSort can't open this as a picture.")
                length = min(int(self.headers.get("Content-Length") or 0),
                             24_000_000 if rest == "api/app/book" else 4_000_000)  # a book brings its captions as pictures
                body = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(body, dict):
                    return self._error(400, "bad request")
                if rest.startswith("api/app/"):
                    if control is None:
                        return self._error(404, "not found")
                    return self._json(200, control.post(rest[8:], body))
                parts = rest.split("/")
                # api/images/<id>  -> confirm or move to a category
                if len(parts) == 3 and parts[:2] == ["api", "images"] and parts[2].isdigit():
                    category = body.get("category")
                    if category is not None and not isinstance(category, str):
                        return self._error(400, "category must be text")
                    item = app.review(int(parts[2]), category)
                    return self._json(200, {"image": item, "summary": app.summary()})
                # api/people/<id>/name {name} | merge {into}; api/faces/<id>/not-this-person
                if (len(parts) == 4 and parts[:2] == ["api", "people"] and parts[2].isdigit()
                        and parts[3] in ("name", "merge")):
                    app.person_action(int(parts[2]), parts[3], body)
                    return self._json(200, {"people": app.people()["people"]})
                if (len(parts) == 4 and parts[:2] == ["api", "faces"] and parts[2].isdigit()
                        and parts[3] == "not-this-person"):
                    app.not_this_person(int(parts[2]))
                    return self._json(200, {"ok": True})
                # api/batch {action, ids, category?} | {action: "undo", items}
                if rest == "api/batch":
                    res = app.batch(body)
                    return self._json(200, {**res, "summary": app.summary()})
                # api/quick {skip: [ids]}: the next groups of look-alikes to check
                if rest == "api/quick":
                    skip = body.get("skip") or []
                    if not isinstance(skip, list) or not all(type(i) is int for i in skip):
                        return self._error(400, "skip must be a list of photo ids")
                    return self._json(200, app.quick(skip))
                # api/some {ids}: these photos (a month, or a spot on the map)
                if rest == "api/some":
                    ids = body.get("ids")
                    if not isinstance(ids, list) or not all(type(i) is int for i in ids):
                        return self._error(400, "ids must be a list of photo ids")
                    return self._json(200, {"images": app.some(ids)})
                if rest == "api/faces/forget":
                    return self._json(200, {"deleted": app.forget_faces(), "summary": app.summary()})
                # api/vault/unlock {passphrase} | passphrase {new, passphrase|recovery_key} | lock
                if rest == "api/vault/passphrase":
                    app.change_passphrase(body)
                    return self._json(200, {"summary": app.summary()})
                if rest == "api/vault/unlock":
                    pw = body.get("passphrase")
                    if not isinstance(pw, str) or not pw:
                        return self._error(400, "Enter the passphrase.")
                    try:
                        app.unlock_vault(pw)
                    except VaultError as e:
                        return self._error(403, str(e))
                    return self._json(200, {"summary": app.summary()})
                if rest == "api/vault/lock":
                    app.lock_vault()
                    return self._json(200, {"summary": app.summary()})
                # api/images/<id>/lock (encrypt) | unlock-file (move back out)
                if (len(parts) == 4 and parts[:2] == ["api", "images"] and parts[2].isdigit()
                        and parts[3] in ("lock", "unlock-file")):
                    if parts[3] == "lock":
                        still = app.lock_photo(int(parts[2]))
                        return self._json(200, {"still_unlocked": still, "summary": app.summary()})
                    item = app.unlock_photo(int(parts[2]))
                    return self._json(200, {"image": item, "summary": app.summary()})
                # api/images/<id>/undo {category, reviewed, corrected_from}: put a
                # review decision back the way it was.
                if (len(parts) == 4 and parts[:2] == ["api", "images"] and parts[2].isdigit()
                        and parts[3] == "undo"):
                    item = app.undo_review(int(parts[2]), body)
                    return self._json(200, {"image": item, "summary": app.summary()})
                # api/images/<id>/also {category, on}: list it in one more folder, or not
                if (len(parts) == 4 and parts[:2] == ["api", "images"] and parts[2].isdigit()
                        and parts[3] == "also"):
                    item = app.also(int(parts[2]), body.get("category"), bool(body.get("on", True)),
                                    bool(body.get("undo")))
                    return self._json(200, {"image": item, "summary": app.summary()})
                # api/images/<id>/favourite {on}
                if (len(parts) == 4 and parts[:2] == ["api", "images"] and parts[2].isdigit()
                        and parts[3] == "favourite"):
                    item = app.favourite(int(parts[2]), bool(body.get("on", True)))
                    return self._json(200, {"image": item, "summary": app.summary()})
                # api/images/<id>/edit {edit: {turn, crop} | null}
                if (len(parts) == 4 and parts[:2] == ["api", "images"] and parts[2].isdigit()
                        and parts[3] == "edit"):
                    wanted = body.get("edit")
                    if wanted is not None and not isinstance(wanted, dict):
                        return self._error(400, "bad edit")
                    item, before = app.edit(int(parts[2]), wanted)
                    return self._json(200, {"image": item, "before": before, "summary": app.summary()})
                # api/images/<id>/faces: where they are, to hide them
                if (len(parts) == 4 and parts[:2] == ["api", "images"] and parts[2].isdigit()
                        and parts[3] == "faces"):
                    return self._json(200, {"faces": app.find_faces(int(parts[2]))})
                if rest == "api/when-where":
                    return self._json(200, app.when_where(body))
                # api/trips {what, trips, name?, photos?} | {undo}
                if rest == "api/trips":
                    return self._json(200, app.change_trip(body))
                # api/images/<id>/ai: does it look AI-made?
                if (len(parts) == 4 and parts[:2] == ["api", "images"] and parts[2].isdigit()
                        and parts[3] == "ai"):
                    return self._json(200, {"image": app.ai_check(int(parts[2]))})
                # api/images/<id>/<trash|restore|sharp>
                if (len(parts) == 4 and parts[:2] == ["api", "images"] and parts[2].isdigit()
                        and parts[3] in ("trash", "restore", "sharp")):
                    item = app.act(int(parts[2]), parts[3])
                    return self._json(200, {"image": item, "summary": app.summary()})
                # api/duplicates/resolve {keep: [...], remove: [...]} | dismiss {ids: [...]}
                if rest in ("api/duplicates/resolve", "api/duplicates/dismiss"):
                    def ids(key):
                        v = body.get(key) or []
                        if not isinstance(v, list) or not all(
                            isinstance(x, int) and not isinstance(x, bool) for x in v
                        ):
                            raise ValueError(f"{key} must be a list of photo ids")
                        return v
                    if rest.endswith("resolve"):
                        app.resolve_duplicates(ids("keep"), ids("remove"))
                    else:
                        app.not_duplicates(ids("ids"))
                    return self._json(200, {"summary": app.summary()})
                return self._error(404, "not found")
            except NoLibrary as e:
                return self._error(409, str(e))
            except KeyError:
                return self._error(404, "no such image")
            except PermissionError as e:
                return self._error(403, str(e))
            except (ValueError, FileNotFoundError, VaultError) as e:
                return self._error(400, str(e))
            except Exception as e:
                return self._error(500, str(e))

    return Handler


class NoLibrary(Exception):
    """The desktop app has no library open yet (first run)."""


class AppProxy:
    """Stands in for the ReviewApp when the desktop app may not have a library
    open yet, or opens another one: every request reaches the current one."""

    def __init__(self, shell):
        object.__setattr__(self, "_shell", shell)

    def __getattr__(self, name):
        if name == "token":
            return self._shell.token
        current = self._shell.app
        if current is None:
            raise NoLibrary("Choose your photos first.")
        return getattr(current, name)


def start_server(app, port: int = 0, control=None) -> tuple[ThreadingHTTPServer, str]:
    """`app`: a ReviewApp, or an AppProxy with `control` (the desktop app's
    actions: setup, sorting, settings...), answering under api/app/."""
    port_ref = {"port": port}
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app, port_ref, control))
    server.daemon_threads = True
    port_ref["port"] = server.server_address[1]
    url = f"http://127.0.0.1:{port_ref['port']}/{app.token}/"
    return server, url


def run(app: ReviewApp, port: int = 0, open_browser: bool = True) -> None:
    server, url = start_server(app, port)
    print("Review screen (only reachable from this computer):")
    print(f"  {url}")
    print("Press Ctrl+C to stop.")
    if open_browser:
        threading.Timer(0.3, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
