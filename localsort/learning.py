"""Learn from your corrections, on-device.

When you confirm or correct a photo, its fingerprint and pixel signature are
kept in the local index with the folder you chose. A new photo that is the same
photo as one of those (an edited copy, a burst shot, a re-save; see
similarity.py) goes where you put that one, instead of where the AI guessed.

Folders you make yourself also learn from the photos you put in them: see
Classifier.add_examples in model.py. Nothing is uploaded or retrained in the
cloud.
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
