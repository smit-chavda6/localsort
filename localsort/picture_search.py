"""Search photos by what they show: "red car", "sunset", "birthday cake".

The words are turned into a fingerprint and compared with every photo's
fingerprint, on this computer. A photo's score is how much closer it is to
"a photo of <your words>" than to a plain "a photo", which cancels out photos
that are simply close to everything.

Each search has its own scale (true receipts score ~0.10, true beaches ~0.04),
so a single cut-off doesn't work. Measured with SigLIP on 216 labelled photos
and 15 searches with known answers, the ranking is the strong part (the top
results were right 88-100% of the time), so:
- "matches": score >= 0.05 and at least 0.6 x the best score for this search
  (found 84% of the true matches; 90% of what it showed was right);
- "might also match": the next ones down to 0.035, at most 12 (together
  97% of the true matches).
"""

from __future__ import annotations

import numpy as np

from .organizer import Index

STRONG = 0.05
RELATIVE = 0.6
WEAK = 0.035
BASELINE = ["a photo", "a picture", "an image", "a photo of something"]


class PictureSearch:
    def __init__(self, clip):
        self.clip = clip  # LazyClip (or anything with .text(list) -> array)
        self._ids: np.ndarray | None = None
        self._mat: np.ndarray | None = None
        self._base: np.ndarray | None = None
        self._query_cache: dict[str, np.ndarray] = {}

    def invalidate(self) -> None:
        """Call after photos are added, removed or restored."""
        self._ids = self._mat = None

    def _unit(self, texts: list[str]) -> np.ndarray:
        v = self.clip.text(texts).mean(axis=0)
        return v / max(float(np.linalg.norm(v)), 1e-12)

    def _load(self, index: Index) -> None:
        rows = [(i, e) for i, e, _ in index.live_with_embeddings() if e]
        if not rows:
            self._ids, self._mat = np.zeros(0, dtype=np.int64), np.zeros((0, 512), np.float32)
            return
        self._ids = np.array([i for i, _ in rows], dtype=np.int64)
        mat = np.stack([np.frombuffer(e, dtype=np.float32) for _, e in rows])
        self._mat = mat / np.linalg.norm(mat, axis=1, keepdims=True).clip(min=1e-12)

    def search(self, index: Index, query: str, limit: int = 60, weak_limit: int = 12,
               only: set[int] | None = None):
        """Returns (matches, maybe): lists of (image_id, score), best first.
        `only`: look among these photos."""
        query = " ".join(query.split())[:200]
        if not query:
            return [], []
        if self._mat is None:
            self._load(index)
        if not len(self._ids):
            return [], []
        if self._base is None:
            self._base = self._unit(BASELINE)
        key = query.lower()
        if key not in self._query_cache:
            if len(self._query_cache) > 200:
                self._query_cache.clear()
            self._query_cache[key] = self._unit([f"a photo of {query}"])
        scores = self._mat @ self._query_cache[key] - self._mat @ self._base
        if only is not None:
            scores = np.where(np.isin(self._ids, list(only)), scores, -np.inf)
        order = np.argsort(-scores)
        bar = max(STRONG, RELATIVE * float(scores[order[0]]))
        matches = [(int(self._ids[i]), float(scores[i])) for i in order if scores[i] >= bar]
        maybe = [(int(self._ids[i]), float(scores[i])) for i in order
                 if WEAK <= scores[i] < bar]
        return matches[:limit], maybe[:weak_limit]
