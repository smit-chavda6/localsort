"""Learn from folders you sorted yourself, before you had LocalSort.

You show it a folder with folders in it. LocalSort looks at some photos of each and
remembers their fingerprints, never the photos: nothing in there is moved, copied
or changed. From then on a photo that looks like the ones in your "Kids football"
goes there.

It's careful, because the simple way made things worse. Feeding 8 personal folders of
30 photos to the sorter's own learning found 89% of the photos that belonged in them,
but pulled in 25% of all others, and photos sorted right fell from 75% to 61%. So a
photo only goes to your folder when it's clearly more like your photos than like
ordinary ones (data/ordinary.npz) and than those in your other folders. See
tests/test_v20.py for the rule and docs/using-the-app.md for what it measured.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import numpy as np

from .learning import to_blob

FEWEST = 6        # photos a folder needs
SAMPLE = 60       # photos looked at in each folder
MOST_FOLDERS = 300
NEAR = 3          # compare with this many of the most similar photos
CLEARLY = 0.08    # how much more alike it must be to your folder than to anything else
BELONG = 0.22     # how alike 8 photos of one kind are at least; a little more for more photos
AGREE = 0.6       # share that must look like one of LocalSort's folders to suggest it

_DATE = re.compile(r"(?:19|20)\d\d(?:[-_. ]?\d\d?){0,2}|\d{1,2}|(?:\d\d?[-_. ])?"
                   r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[-_. ]?(?:\d{2,4})?", re.I)
_OCCASION = re.compile(r"(?:19|20)\d\d|\b(?:trip|tour|holiday|vacation|wedding|shaadi|shadi|birthday|party|function)\b", re.I)


@lru_cache(maxsize=1)
def _ordinary() -> tuple[np.ndarray, np.ndarray] | None:
    from .model import EMBED_MODEL

    try:
        with np.load(Path(__file__).parent / "data" / "ordinary.npz", allow_pickle=False) as z:
            if str(z["model"]) != EMBED_MODEL:
                return None
            v = z["photos"].astype(np.float32)
            return z["centre"], v / np.linalg.norm(v, axis=1, keepdims=True)
    except (OSError, KeyError, ValueError):
        return None


def _nearest(sims: np.ndarray) -> np.ndarray:
    """Mean of the NEAR highest in each row."""
    k = min(NEAR, sims.shape[1])
    return np.partition(sims, -k, axis=1)[:, -k:].mean(axis=1) if k else np.full(len(sims), -1.0, np.float32)


class Taught:
    """The folders you taught. folder(fingerprint) says where a photo goes, or None."""

    def __init__(self, groups: dict[str, np.ndarray], others: dict[str, np.ndarray], centre, ordinary):
        self.centre = centre
        unit = lambda e: self._unit(np.atleast_2d(e))  # noqa: E731
        self.names = list(groups)
        self.mine = {n: unit(e) for n, e in groups.items()}
        # What each folder is compared with: your other photos, and ordinary ones except
        # those that would fit right in (your beach photos look like ordinary beaches).
        self.rest = {}
        for n, own in self.mine.items():
            within = own @ own.T
            np.fill_diagonal(within, -1)
            fits = np.quantile(_nearest(within), 0.2) if len(own) > NEAR else 1.0
            parts = [ordinary[_nearest(ordinary @ own.T) < fits]]
            parts += [v for m, v in self.mine.items() if m != n]
            parts += [unit(v) for m, v in others.items() if m != n]
            self.rest[n] = np.vstack(parts)

    def _unit(self, e: np.ndarray) -> np.ndarray:
        v = e - self.centre
        return v / np.linalg.norm(v, axis=1, keepdims=True).clip(min=1e-12)

    @classmethod
    def from_rows(cls, rows, checked=()) -> "Taught | None":
        """rows: (fingerprint, folder) you taught. checked: the same for photos in the
        library you checked; they correct what was taught."""
        known = _ordinary()
        groups: dict[str, list] = {}
        for blob, folder in rows:
            groups.setdefault(folder, []).append(np.frombuffer(blob, dtype=np.float32))
        others: dict[str, list] = {}
        for blob, folder in checked:
            (groups if folder in groups else others).setdefault(folder, []).append(np.frombuffer(blob, dtype=np.float32))
        groups = {n: v for n, v in groups.items() if len(v) >= FEWEST}
        if known is None or not groups:
            return None
        return cls({n: np.stack(v) for n, v in groups.items()}, {n: np.stack(v) for n, v in others.items()}, *known)

    def folder(self, emb: np.ndarray) -> str | None:
        if emb.shape[-1] != len(self.centre):
            return None
        v = self._unit(emb[None, :])
        best, name = CLEARLY, None
        for n in self.names:
            lead = float(_nearest(v @ self.mine[n].T)[0] - _nearest(v @ self.rest[n].T)[0])
            if lead > best:
                best, name = lead, n
        return name


def apply_taught(preds, taught: Taught | None, least: float = 0.5):
    if taught is not None:
        for p in preds:
            if p.embedding is None or p.learned:
                continue
            name = taught.folder(p.embedding)
            if name and name != p.category:
                p.category, p.learned, p.confidence = name, True, max(p.confidence, least)
    return preds


# --- looking at your folders -----------------------------------------------------
def groups_in(root: Path, exclude: Path | None = None) -> dict[str, list[Path]]:
    """{folder: photos}. Folders that are only dates ("Birds/2019/03") count as the one
    they're in."""
    from .organizer import find_images

    out: dict[str, list[Path]] = {}
    for p in find_images(root, exclude=exclude):
        parts = [x for x in p.relative_to(root).parts[:-1] if not _DATE.fullmatch(x.strip())]
        if parts:
            out.setdefault("/".join(parts[:2]), []).append(p)
    if not out:  # one folder with photos: that's the one to learn
        out = {root.name: find_images(root, exclude=exclude)}
    return dict(list(out.items())[:MOST_FOLDERS])


def _simple(name: str) -> str:
    words = re.findall(r"\w+", name.lower())
    return " ".join(w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words if not w.isdigit())


def _same_name(name: str, folders: list[str]) -> str | None:
    """A folder LocalSort already has with this name, also in Hindi or Gujarati."""
    from .words import english

    last = name.split("/")[-1]
    for wanted in dict.fromkeys((_simple(name.replace("/", " ")), _simple(last), _simple(english(last)[0]))):
        for f in folders if wanted else ():
            if wanted in (_simple(f.replace("/", " ")), _simple(f.split("/")[-1])):
                return f
    return None


def suggest(groups: dict[str, np.ndarray], guesses: dict[str, list[str]], folders: list[str]) -> dict[str, dict]:
    """For each folder you have: where its kind of photo should go.
    {to: folder name or None (don't learn it), why: name | looks | yours | mixed | occasion | few}"""
    from .organizer import safe_category_name

    known = _ordinary()
    big = {n: e for n, e in groups.items() if len(e) >= FEWEST}
    out = {n: {"to": None, "why": "few"} for n in groups if n not in big}
    if known is None or not big:
        return out
    centre, _ = known
    unit = {n: (e - centre) / np.linalg.norm(e - centre, axis=1, keepdims=True).clip(min=1e-12) for n, e in big.items()}
    for n, own in unit.items():
        within = own @ own.T
        np.fill_diagonal(within, -1)
        inside = _nearest(within)
        together = float(np.median(inside))
        named = _same_name(n, folders)
        top = max(set(guesses[n]), key=guesses[n].count)
        if together < BELONG + 0.05 * np.log2(len(own) / 8) and not named:
            out[n] = {"to": None, "why": "mixed"}
        elif named:
            out[n] = {"to": named, "why": "name"}
        elif _OCCASION.search(n):
            out[n] = {"to": None, "why": "occasion"}
        elif guesses[n].count(top) >= AGREE * len(guesses[n]):
            out[n] = {"to": top, "why": "looks"}
        else:
            try:
                out[n] = {"to": safe_category_name(n), "why": "yours"}
            except ValueError:
                out[n] = {"to": None, "why": "mixed"}
        out[n]["together"] = round(together, 2)
    return out


def look(root: Path, classifier, folders: list[str], exclude: Path | None = None,
         progress=lambda done, total: None, should_stop=lambda: False) -> dict:
    """Look at the photos in your folders. {folders: [...], found: {name: rows to keep}}"""
    from PIL import Image

    from .quality import analyze

    groups = groups_in(root, exclude)
    chosen = {}
    for name, files in groups.items():
        k = min(SAMPLE, len(files))
        chosen[name] = [files[int((i + 0.5) * len(files) / k)] for i in range(k)]
    total, done = sum(map(len, chosen.values())), 0
    found, guesses = {}, {}
    for name, files in chosen.items():
        rows = []
        for path in files:
            if should_stop():
                return {"folders": [], "found": {}, "stopped": True}
            try:
                with Image.open(path) as im:
                    im.load()
                    rows.append((classifier.classify([im])[0], analyze(im).get("pixsig")))
            except Exception:
                pass  # not a picture after all
            done += 1
            progress(done, total)
        found[name] = [(p.embedding, sig) for p, sig in rows]
        guesses[name] = [p.category for p, _ in rows]
    advice = suggest({n: np.stack([e for e, _ in r]) if r else np.zeros((0, 1)) for n, r in found.items()}, guesses, folders)
    listed = [{"name": n, "photos": len(groups[n]), **advice[n]} for n in groups if n in advice]
    listed.sort(key=lambda f: (f["to"] is None, -f["photos"]))
    return {"folders": listed, "found": found}


# --- what was learned -------------------------------------------------------------
SCHEMA = """CREATE TABLE IF NOT EXISTS taught (id INTEGER PRIMARY KEY, source TEXT, name TEXT, folder TEXT,
            embedding BLOB, pixsig BLOB, embed_model TEXT, created REAL);"""


def learn(index, source: str, found: dict, choices: dict[str, str]) -> int:
    """Remember the folders you chose: {your folder: LocalSort folder}. Teaching the same
    source again replaces what it taught before. Returns the number of photos."""
    import time

    from .categories import DEFAULT_CATEGORIES
    from .model import EMBED_MODEL
    from .organizer import safe_category_name

    choices = {n: safe_category_name(to) for n, to in choices.items() if n in found}
    have = {c.lower(): c for c in (*DEFAULT_CATEGORIES, *index.folders())}
    index.db.execute("DELETE FROM taught WHERE source=?", (source,))
    n = 0
    for name, to in choices.items():
        to = have.setdefault(to.lower(), to)
        # No describing words: the name alone ("Mix 2") would attract the wrong photos.
        if to not in DEFAULT_CATEGORIES:
            index.add_folder(to, [], "yours")
        for emb, sig in found[name]:
            index.db.execute("INSERT INTO taught (source, name, folder, embedding, pixsig, embed_model, created)"
                             " VALUES (?,?,?,?,?,?,?)", (source, name, to, to_blob(emb), sig, EMBED_MODEL, time.time()))
            n += 1
    index.commit()
    return n


def lessons_from(index) -> list[dict]:
    """What it has learned from, for the settings screen."""
    rows = index.db.execute("SELECT source, folder, COUNT(*) FROM taught GROUP BY source, folder ORDER BY MIN(id)")
    out: dict[str, dict] = {}
    for source, folder, n in rows:
        s = out.setdefault(source, {"source": source, "folders": [], "photos": 0})
        s["folders"].append(folder)
        s["photos"] += n
    return list(out.values())


def forget(index, source: str) -> None:
    index.db.execute("DELETE FROM taught WHERE source=?", (source,))
    index.commit()
