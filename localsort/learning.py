"""Learn from your corrections, on-device.

When you confirm or correct a photo, its fingerprint and pixel signature are
kept in the local index with the folder you chose. A new photo that is the same
photo as one of those (an edited copy, a burst shot, a re-save; see
similarity.py) goes where you put that one, instead of where the AI guessed.

It also learns habits: when you have moved two or more photos from one folder to
another, new photos the AI would put in the first folder go to the second if they
look more like the ones you moved than like the ones you left (see Habits).
Nothing is uploaded or retrained in the cloud.
"""

from __future__ import annotations

import numpy as np

from .quality import pixel_similarity
from .similarity import CANDIDATE, same_photo


class ExampleBank:
    def __init__(self, embeddings: np.ndarray, categories: list[str], pixsigs: list[bytes | None]):
        self.embeddings = embeddings.astype(np.float32)
        self.categories = categories
        self.pixsigs = pixsigs

    @classmethod
    def from_rows(cls, rows) -> "ExampleBank | None":
        """rows: iterable of (embedding_bytes, category, pixsig_bytes_or_None)."""
        vecs, cats, sigs = [], [], []
        for row in rows:
            blob, cat = row[0], row[1]
            sig = row[2] if len(row) > 2 else None
            if blob:
                v = np.frombuffer(blob, dtype=np.float32)
                vecs.append(v / max(float(np.linalg.norm(v)), 1e-12))
                cats.append(cat)
                sigs.append(sig)
        if not vecs:
            return None
        return cls(np.stack(vecs), cats, sigs)

    def __len__(self) -> int:
        return len(self.categories)

    def match(self, emb: np.ndarray, pixsig: bytes | None) -> tuple[str, float] | None:
        """The folder of an example that is the same photo, with its similarity."""
        if self.embeddings.shape[1] != emb.shape[0]:
            return None  # fingerprints from a different model
        sims = self.embeddings @ (emb / max(float(np.linalg.norm(emb)), 1e-12))
        best = None
        for i in np.argsort(-sims):
            if sims[i] < CANDIDATE:
                break
            if same_photo(float(sims[i]), pixel_similarity(pixsig, self.pixsigs[i])):
                best = (self.categories[i], float(sims[i]))
                break
        return best


class Habits:
    """What you keep moving: from which folder, to which.

    Deliberately narrow. Letting every confirmed photo pull similar photos into
    its folder sounds better, but on 646 real photos it broke almost as many as it
    fixed. So this only acts between two folders you have corrected between, at
    least LEAST times, and compares with the photos you left where they were. In
    simulations it was cautious: after 2 moves it caught 6% of the other photos
    that belonged in the new folder, after 3 moves 20%, and it wrongly moved at
    most 1 in 100 of the rest."""

    LEAST = 2       # moves between the same two folders before it's a habit
    CLOSEST = 2     # compare with this many of the most similar photos
    CLEARLY = 0.05  # how much more alike it must be to the ones you moved
    ALIKE = 0.65    # and it must really look like them

    def __init__(self, moved: dict[tuple[str, str], np.ndarray], stayed: dict[str, np.ndarray]):
        self.moved, self.stayed = moved, stayed

    @classmethod
    def from_rows(cls, rows) -> "Habits | None":
        """rows: (embedding_bytes, folder now, folder it was corrected from or None)."""
        moved: dict[tuple[str, str], list] = {}
        stayed: dict[str, list] = {}
        for blob, now, before in rows:
            v = np.frombuffer(blob, dtype=np.float32)
            v = v / max(float(np.linalg.norm(v)), 1e-12)
            stayed.setdefault(now, []).append(v)
            if before and before != now and not before.startswith("_"):
                moved.setdefault((before, now), []).append(v)
        moved = {k: np.stack(v) for k, v in moved.items() if len(v) >= cls.LEAST}
        if not moved:
            return None
        return cls(moved, {k: np.stack(stayed[k]) for k in {a for a, _ in moved} if k in stayed})

    def _likeness(self, group: np.ndarray | None, v: np.ndarray) -> float:
        if group is None or group.shape[1] != v.shape[0]:
            return 0.0
        return float(np.sort(group @ v)[-self.CLOSEST:].mean())

    def folder(self, category: str, emb: np.ndarray) -> str | None:
        """Where you would put a photo the AI wants to file in `category`."""
        v = emb / max(float(np.linalg.norm(emb)), 1e-12)
        options = [(self._likeness(g, v), new) for (old, new), g in self.moved.items()
                   if old == category]
        if not options:
            return None
        like, new = max(options)
        if like < self.ALIKE or like - self._likeness(self.stayed.get(category), v) < self.CLEARLY:
            return None
        return new


def apply_habits(preds, habits: Habits | None):
    if habits is not None:
        for p in preds:
            if p.embedding is None or p.learned:
                continue
            new = habits.folder(p.category, p.embedding)
            if new:
                p.category, p.learned = new, True
    return preds


def apply_examples(preds, bank: ExampleBank | None, pixsigs: list[bytes | None] | None = None):
    """Photos that are the same photo as one you sorted go where you put it."""
    if bank is None:
        return preds
    for i, p in enumerate(preds):
        if p.embedding is None:
            continue
        hit = bank.match(p.embedding, pixsigs[i] if pixsigs else None)
        if hit:
            cat, sim = hit
            p.confidence = max(p.confidence, sim) if p.category == cat else max(sim, 0.9)
            p.category = cat
            p.learned = True
    return preds


def to_blob(emb) -> bytes | None:
    if emb is None:
        return None
    return np.asarray(emb, dtype=np.float32).tobytes()
