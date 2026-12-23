"""Quick check: put unchecked photos that look alike together, so one click settles them.

A group is always photos LocalSort filed in the *same* folder and that also look
alike. Being filed together alone isn't enough: one wrong photo among nine beaches
is easy to spot, one wrong photo among nine unrelated ones isn't. Photos whose
closest look-alikes in the library are mostly in other folders come first and are
marked. (LocalSort's own confidence doesn't help here: in testing it was no lower
for misfiled photos.)

Everything uses fingerprints already stored when the photo was sorted.
"""

from __future__ import annotations

import numpy as np

from .organizer import REVIEW_FOLDER, Index

ALIKE = 0.60  # how alike two photos must be to share a group (measured, see docs/using-the-app.md)
MOST = 12  # all of a group's photos must be big enough to judge at once
FEWEST = 2
WORTH_OFFERING = 0.04  # other folders scoring less than this for the group are just noise
NEIGHBOURS = 7  # library photos each one is compared with to find doubtful ones
_BLOCK = 2000  # photos compared at once; keeps memory small in big libraries


def _split(mat: np.ndarray, alike: float) -> list[list[int]]:
    """Rows into groups. Each member is alike to the photo the group started from and
    to the group as a whole, so a group can't drift from beaches to boats."""
    sims = mat @ mat.T
    left = np.ones(len(mat), dtype=bool)
    close = sims >= alike
    out = []
    # The photo with the most look-alikes starts first: big, tidy groups before scraps.
    for seed in np.argsort(-close.sum(axis=1), kind="stable"):
        if not left[seed]:
            continue
        near = np.flatnonzero(close[seed] & left)
        near = near[np.argsort(-sims[seed, near], kind="stable")]
        group = [int(seed)]
        for i in near:
            if len(group) == MOST:
                break
            if i != seed and sims[i, group].mean() >= alike:
                group.append(int(i))
        if len(group) >= FEWEST:
            left[group] = False
            out.append(group)
    return out


def find(index: Index, alike: float = ALIKE, skip: set[int] = frozenset()) -> list[dict]:
    """[{category, items, choices: [{category, score}]}], biggest first.

    `choices` are the folders that suit the group as a whole, best first. For photos
    LocalSort was sure enough to file, their folder is the first; for the unsure pile
    it's only a suggestion."""
    folders: dict[str, list[tuple[dict, np.ndarray]]] = {}
    items = {i["id"]: i for i in index.list_images(unreviewed_only=True)}
    for image_id, blob, _ in index.live_with_embeddings():
        item = items.get(image_id)
        if item and blob and image_id not in skip:
            folders.setdefault(item["category"], []).append((item, np.frombuffer(blob, dtype=np.float32)))
    groups = []
    for category, members in folders.items():
        # Neighbours in time are the likeliest look-alikes, so blocks follow the date.
        members.sort(key=lambda m: (m[0]["taken"] or "", m[0]["id"]))
        for start in range(0, len(members), _BLOCK):
            block = members[start:start + _BLOCK]
            mat = np.stack([v for _, v in block])
            mat = mat / np.linalg.norm(mat, axis=1, keepdims=True).clip(min=1e-12)
            for rows in _split(mat, alike):
                groups.append(_describe(category, [block[r][0] for r in rows]))
    groups.sort(key=lambda g: (g["category"] == REVIEW_FOLDER, -len(g["items"]), g["category"],
                               g["items"][0]["id"]))
    return groups


def _describe(category: str, items: list[dict]) -> dict:
    total: dict[str, float] = {}
    for it in items:
        for c, s in it["scores"].items():
            total[c] = total.get(c, 0.0) + s / len(items)
    total.pop(REVIEW_FOLDER, None)
    ranked = sorted(total, key=lambda c: -total[c])
    if category != REVIEW_FOLDER:
        ranked = [category] + [c for c in ranked if c != category]

    return {"category": category, "items": items,
            "choices": [{"category": c, "score": total.get(c, 0.0)} for c in ranked[:3]
                        if c == category or total.get(c, 0.0) >= WORTH_OFFERING]}


def mark_doubtful(index: Index, groups: list[dict]) -> None:
    """Add `doubtful` (ids) to each group, and put those photos first."""
    rows = [(i, b) for i, b, _ in index.live_with_embeddings() if b]
    folder = {i: c for i, c in index.db.execute("SELECT id, category FROM images")}
    ids = np.array([i for i, _ in rows])
    where = np.array([folder[i] for i, _ in rows])
    mat = np.stack([np.frombuffer(b, dtype=np.float32) for _, b in rows]) if rows else np.zeros((0, 1))
    mat = mat / np.linalg.norm(mat, axis=1, keepdims=True).clip(min=1e-12)
    at = {int(i): n for n, i in enumerate(ids)}
    known = where != REVIEW_FOLDER  # the unsure pile says nothing about where a photo belongs
    for g in groups:
        g["doubtful"] = []
        if g["category"] == REVIEW_FOLDER or known.sum() <= NEIGHBOURS:
            continue
        mine = [at[i["id"]] for i in g["items"]]
        sims = mat[mine] @ mat.T
        sims[:, ~known] = -2
        sims[np.arange(len(mine)), mine] = -2
        # A folder of three photos has only two others to be near.
        k = min(NEIGHBOURS, max(1, int((where == g["category"]).sum()) - 1))
        near = np.argpartition(-sims, k, axis=1)[:, :k]
        elsewhere = (where[near] != g["category"]).sum(axis=1)
        g["doubtful"] = [i["id"] for i, n in zip(g["items"], elsewhere) if n * 2 > k]
        g["items"].sort(key=lambda i: i["id"] not in g["doubtful"])
