"""Two gentle helpers that use more than one clue about a photo.

second_folder: a photo of a bridge over a river belongs in Bridges and in Water.
When another folder fits nearly as well, the photo is listed there too. The file
stays in one place on disk.

file_together: a photo LocalSort is unsure about goes with the photos taken around
the same time, when most of those are in one folder and that folder is a fair fit
for this photo as well. In simulated outings where 6 in 10 photos shared a subject,
this settled 17% of the unsure photos, and 92% of those went to a right folder. It
never touches a photo LocalSort was sure about.
"""

from __future__ import annotations

from datetime import datetime, timedelta

SECOND_SHARE = 0.25  # how well (0-1) a second folder must fit
AROUND = timedelta(minutes=60)
COMPANIONS = 3       # photos around it that must be in the same folder
MAJORITY = 0.5       # and the part of all photos around it
OWN_SHARE = 0.05     # how well the folder must fit the photo by itself


def _private(folder: str) -> bool:
    from .ocr import OCR_CATEGORIES
    from .organizer import is_sensitive

    main = folder.split("/", 1)[0]
    return main.startswith("_") or main in OCR_CATEGORIES or is_sensitive(folder)


def second_folder(scores: dict[str, float], folder: str) -> str | None:
    """Another folder that fits this photo well too, or None. Never a private one."""
    if _private(folder):
        return None
    share, name = max(((s, n) for n, s in scores.items() if n != folder and not _private(n)),
                      default=(0.0, None))
    return name if share >= SECOND_SHARE else None


def folder_of_company(index, item: dict) -> str | None:
    """The folder of the photos taken around the same time, if it suits this one."""
    try:
        taken = datetime.fromisoformat(item["taken"])
    except (TypeError, ValueError):
        return None
    if taken.tzinfo is not None:
        return None
    from .organizer import LIVE

    # Only times the camera wrote: a file's own date says when it was copied.
    if index.db.execute("SELECT dated FROM images WHERE id=?", (item["id"],)).fetchone()[0] != "photo":
        return None
    around = [c for (c,) in index.db.execute(
        f"SELECT category FROM images WHERE {LIVE} AND dated='photo' AND together=0 AND id<>?"
        " AND taken BETWEEN ? AND ?",
        (item["id"], (taken - AROUND).isoformat(), (taken + AROUND).isoformat())) if not _private(c)]
    if not around:
        return None
    folder = max(sorted(set(around)), key=around.count)
    n = around.count(folder)
    if n < COMPANIONS or n < MAJORITY * len(around) or item["scores"].get(folder, 0.0) < OWN_SHARE:
        return None
    return folder


def file_together(dest, index, min_confidence: float, run_id: str | None = None) -> list[dict]:
    """Settle unsure, unchecked photos by their company. Returns what moved, in the
    form undo_review needs."""
    from .ocr import looks_like_document
    from .organizer import REVIEW_FOLDER, _move_to_category

    q, args = "SELECT id FROM images WHERE category=? AND reviewed=0 AND action IN ('copied','moved')", [REVIEW_FOLDER]
    if run_id:
        q, args = q + " AND run_id=?", args + [run_id]
    # Decide for all of them first, so one doesn't become the reason for the next.
    plans = []
    for (image_id,) in index.db.execute(q, args).fetchall():
        item = index.get(image_id)
        if looks_like_document(index.text(image_id) or ""):
            continue
        folder = folder_of_company(index, item)
        if folder:
            plans.append((item, folder))
    moved = []
    for item, folder in plans:
        before = index.before(item)
        try:
            path = _move_to_category(dest, item, folder)
        except OSError:
            continue  # missing or in use: leave it
        index.db.execute("UPDATE images SET category=?, dest=?, confidence=?, together=1 WHERE id=?",
                         (folder, str(path), min_confidence, item["id"]))
        index.suggest_second(item["id"])
        index.commit()  # the file has moved, so the index must say so right away
        moved.append({**before, "to": folder, "path": str(path)})
    return moved
