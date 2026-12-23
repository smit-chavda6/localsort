"""Find exact copies and near-identical shots in a sorted library.

- Exact copies: identical file content (same SHA-256).
- Similar shots: the AI fingerprint AND the pixel signature both agree (see
  similarity.py for the rule and how it was measured).

Everything is computed locally from the index; no image is re-read.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .organizer import Index
from .quality import DEFAULT_BLUR_THRESHOLD, pixel_similarity
from .similarity import CANDIDATE, MEANING, same_photo

DEFAULT_SIMILARITY = MEANING
_CHUNK = 1024  # rows compared at a time, so memory stays small for big libraries


class _UnionFind:
    def __init__(self):
        self.parent: dict[int, int] = {}

    def find(self, x: int) -> int:
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def _pairs(index: Index, threshold: float = MEANING) -> list[tuple[int, int, str]]:
    rows = index.live_with_embeddings()
    pairs: list[tuple[int, int, str]] = []
    by_sha: dict[str, list[int]] = {}
    for i, _, sha in rows:
        if sha:
            by_sha.setdefault(sha, []).append(i)
    for ids in by_sha.values():
        for b in ids[1:]:
            pairs.append((ids[0], b, "exact"))

    with_emb = [(i, np.frombuffer(e, dtype=np.float32)) for i, e, _ in rows if e]
    sigs = index.pixel_signatures()
    # `threshold` moves the main meaning bar (e.g. from the command line); the
    # pixel check always applies.
    shift = threshold - MEANING
    if len(with_emb) > 1:
        ids = np.array([i for i, _ in with_emb])
        mat = np.stack([v for _, v in with_emb])
        mat /= np.linalg.norm(mat, axis=1, keepdims=True).clip(min=1e-12)
        for start in range(0, len(ids), _CHUNK):
            block = mat[start:start + _CHUNK] @ mat.T
            for r, c in zip(*np.nonzero(block >= CANDIDATE + max(0.0, shift))):
                a, b = int(ids[start + r]), int(ids[c])
                if a < b and same_photo(float(block[r, c]) - shift,
                                        pixel_similarity(sigs.get(a), sigs.get(b))):
                    pairs.append((a, b, "similar"))
    return pairs


def _best(items: list[dict]) -> int:
    """Suggest which photo to keep: most pixels, then not blurry, then the larger
    file (less compression), then the one you reviewed, then the oldest.

    Sharpness is only used as blurry / not blurry: JPEG compression adds fake
    fine detail, so a raw sharpness score would favour heavily compressed copies.
    """
    def score(it):
        sharp = it.get("sharpness")
        return (
            (it.get("width") or 0) * (it.get("height") or 0),
            sharp is None or sharp >= DEFAULT_BLUR_THRESHOLD,
            it.get("size") or 0,
            it.get("reviewed", False),
            -it["id"],
        )
    return max(items, key=score)["id"]


def find_groups(index: Index, threshold: float = DEFAULT_SIMILARITY) -> list[dict]:
    """Groups of 2+ photos. Each: {kind: 'exact'|'similar', keep: id, items: [rows]}."""
    pairs = _pairs(index, threshold)
    ignored = index.not_duplicate_pairs()
    uf = _UnionFind()
    for a, b, _ in pairs:
        if (min(a, b), max(a, b)) not in ignored:
            uf.union(a, b)
    members: dict[int, list[int]] = {}
    for x in list(uf.parent):
        members.setdefault(uf.find(x), []).append(x)

    groups = []
    for ids in members.values():
        if len(ids) < 2:
            continue
        items = [index.get(i) for i in sorted(ids)]
        items = [it for it in items if it and Path(it["dest"]).is_file()]
        if len(items) < 2:
            continue
        shas = {(it["sha256"], str(it["edited"])) for it in items}
        groups.append({
            "kind": "exact" if len(shas) == 1 else "similar",
            "keep": _best(items),
            "items": items,
        })
    # Exact copies first (no-brainers), then bigger groups.
    groups.sort(key=lambda g: (g["kind"] != "exact", -len(g["items"]), g["items"][0]["id"]))
    return groups


def reclaimable_bytes(groups: list[dict]) -> int:
    return sum(
        (it.get("size") or 0) for g in groups for it in g["items"] if it["id"] != g["keep"]
    )


def backfill(index: Index, embedder=None, progress=None) -> tuple[int, int]:
    """Fill in sharpness/size (and fingerprints, if an embedder is given) for photos
    sorted by older versions. Returns (updated, failed)."""
    from PIL import Image

    from .learning import to_blob
    from .quality import analyze

    todo = index.missing_quality(want_embeddings=embedder is not None)
    done = failed = 0
    for n, (image_id, path, needs_embedding) in enumerate(todo, 1):
        p = Path(path)
        try:
            with Image.open(p) as im:
                im.load()
                index.set_quality(image_id, analyze(im), p.stat().st_size)
                if needs_embedding and embedder is not None:
                    index.db.execute(
                        "UPDATE images SET embedding=? WHERE id=?",
                        (to_blob(embedder(im)), image_id),
                    )
            done += 1
        except Exception:
            failed += 1
        if n % 50 == 0:
            index.commit()
        if progress:
            progress(n, len(todo))
    index.commit()
    return done, failed
