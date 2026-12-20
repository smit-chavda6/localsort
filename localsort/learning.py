"""Learn from your corrections, on-device.

When you confirm or correct an image on the review screen, its fingerprint
(a 512-number CLIP embedding, which cannot be turned back into the photo) is
kept in the local index with the category you chose. When a new image looks
very similar to one of those examples, it follows your choice instead of the
model's guess. Nothing is uploaded; nothing is retrained in the cloud.
"""

from __future__ import annotations

import numpy as np

# Cosine similarity between two image fingerprints at or above which we trust
# your example over the model. Measured with this model: cropped, brightened,
# resized or mirrored copies of a photo score ~0.96-0.98; unrelated photos score
# ~0.4-0.6. So only near-identical shots (bursts, edits, re-saves) follow your choice.
DEFAULT_THRESHOLD = 0.88


class ExampleBank:
    def __init__(self, embeddings: np.ndarray, categories: list[str]):
        self.embeddings = embeddings.astype(np.float32)
        self.categories = categories

    @classmethod
    def from_rows(cls, rows) -> "ExampleBank | None":
        """rows: iterable of (embedding_bytes, category)."""
        vecs, cats = [], []
        for blob, cat in rows:
            if blob:
                v = np.frombuffer(blob, dtype=np.float32)
                vecs.append(v / max(float(np.linalg.norm(v)), 1e-12))
                cats.append(cat)
        if not vecs:
            return None
        return cls(np.stack(vecs), cats)

    def __len__(self) -> int:
        return len(self.categories)

    def nearest(self, emb: np.ndarray) -> tuple[str, float]:
        sims = self.embeddings @ (emb / max(float(np.linalg.norm(emb)), 1e-12))
        i = int(sims.argmax())
        return self.categories[i], float(sims[i])


def apply_examples(preds, bank: ExampleBank | None, threshold: float = DEFAULT_THRESHOLD):
    """Override predictions that closely match one of your reviewed examples."""
    if bank is None:
        return preds
    for p in preds:
        if p.embedding is None:
            continue
        cat, sim = bank.nearest(p.embedding)
        if sim >= threshold:
            same = p.category == cat
            p.confidence = max(p.confidence, sim) if same else sim
            p.category = cat
            p.learned = True
    return preds


def to_blob(emb) -> bytes | None:
    if emb is None:
        return None
    return np.asarray(emb, dtype=np.float32).tobytes()
