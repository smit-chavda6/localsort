"""Search photos by what they show: "red car", "sunset", "birthday cake".

The words are turned into a CLIP fingerprint and compared with every photo's
fingerprint, on this computer. A photo's score is how much closer it is to
"a photo of <your words>" than to a plain "a photo", which cancels out photos
that are simply close to everything.

Measured on sample photos (score = that difference):
- clear matches ("cat", "coffee", "astronaut", "grass", "chat messages"): +0.025 to +0.07
- borderline true matches ("a woman" for an astronaut portrait): ~+0.015
- non-matches: at most ~+0.018
So: >= STRONG are matches, WEAK..STRONG are shown separately as "might also match".
"""

from __future__ import annotations

import numpy as np

from .organizer import Index

STRONG = 0.02
WEAK = 0.012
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

    def search(self, index: Index, query: str, limit: int = 60, weak_limit: int = 8):
        """Returns (matches, maybe): lists of (image_id, score), best first."""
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
        order = np.argsort(-scores)
        matches = [(int(self._ids[i]), float(scores[i])) for i in order if scores[i] >= STRONG]
        maybe = [(int(self._ids[i]), float(scores[i])) for i in order
                 if WEAK <= scores[i] < STRONG]
        return matches[:limit], maybe[:weak_limit]
