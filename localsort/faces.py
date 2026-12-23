"""On-device face grouping: find faces, group them by person, let you name people.

Opt-in. Nothing about faces is computed until you run `localsort faces` (or
sort/watch with --faces). Face data is biometric, so:
- it is computed and stored only on this computer, in the library's index;
- `localsort faces --forget` deletes all of it;
- locked photos are never scanned, and locking a photo deletes its face data.

Models (OpenCV Zoo, run with OpenCV on your CPU):
- YuNet finds faces (MIT license).
- SFace turns each face into 128 numbers (Apache-2.0 license).

Grouping threshold, measured on 60 real photos of 20 people (LFW), including
several look-alike older men in suits: the same person's faces scored 0.455 to
0.85; different people at most 0.347. Faces join a person at >= 0.40.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

FACE_MODELS = {
    "face_detection_yunet_2023mar.onnx": {
        "repo": "opencv/face_detection_yunet",
        "revision": "3cc26e7f1014a5ee5d74a42acee58bafc9d0a310",
        "sha256": "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    },
    "face_recognition_sface_2021dec.onnx": {
        "repo": "opencv/face_recognition_sface",
        "revision": "3d7082438a6e4551e840c9b2bb60b71e8da4b524",
        "sha256": "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
    },
}
DETECT_SCORE = 0.8  # how sure the detector must be that it's a face
MIN_FACE = 32  # pixels; smaller faces are too blurry to recognise reliably
MAX_SIDE = 1600  # photos are scaled down to this for detection
SAME_PERSON = 0.40  # see the module docstring
MERGE_GROUPS = 0.45  # two groups whose averages are this close are one person


def face_model_dir() -> Path:
    from .model import part_home

    return part_home("faces", "face_recognition_sface_2021dec.onnx")


def models_installed(model_dir: Path | None = None) -> bool:
    d = Path(model_dir or face_model_dir())
    return all((d / n).is_file() for n in FACE_MODELS)


def verify_models(model_dir: Path) -> None:
    from .model import sha256_file

    for name, info in FACE_MODELS.items():
        p = model_dir / name
        if not p.is_file():
            raise FileNotFoundError(
                f"Face models missing in {model_dir}. Run `localsort setup` once.")
        if sha256_file(p) != info["sha256"]:
            raise RuntimeError(f"{name} doesn't match its expected checksum. "
                               "Delete it and run `localsort setup` again.")


def download_models(model_dir: Path | None = None, log=print, progress=None) -> None:
    """progress(file_name, file_number, done_bytes, total_bytes), if given."""
    from .model import sha256_file
    from .setup_model import fetch

    d = Path(model_dir or face_model_dir())
    d.mkdir(parents=True, exist_ok=True)
    for i, (name, info) in enumerate(FACE_MODELS.items(), 1):
        target = d / name
        if not target.is_file():
            url = f"https://huggingface.co/{info['repo']}/resolve/{info['revision']}/{name}"
            log(f"Downloading {name} ...")
            fetch(url, target, progress and (lambda dn, t, name=name, i=i: progress(name, i, dn, t)))
        if sha256_file(target) != info["sha256"]:
            target.unlink()
            raise RuntimeError(f"Checksum mismatch for {name}; the download was deleted.")


class FaceEngine:
    """Finds faces and makes a 128-number fingerprint for each."""

    def __init__(self, model_dir: Path | None = None):
        import cv2

        d = Path(model_dir or face_model_dir())
        verify_models(d)
        try:  # OpenCV prints harmless backend notices; keep the terminal clean
            cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
        except AttributeError:
            pass
        self._cv2 = cv2
        self.detector = cv2.FaceDetectorYN.create(
            str(d / "face_detection_yunet_2023mar.onnx"), "", (320, 320), DETECT_SCORE, 0.3, 5000)
        self.recognizer = cv2.FaceRecognizerSF.create(
            str(d / "face_recognition_sface_2021dec.onnx"), "")

    def faces(self, img: Image.Image) -> list[dict]:
        """[{box: (x, y, w, h) as fractions of the photo, score, embedding}]"""
        im = ImageOps.exif_transpose(img).convert("RGB")
        scale = min(1.0, MAX_SIDE / max(im.size))
        if scale < 1:
            im = im.resize((round(im.width * scale), round(im.height * scale)), Image.BILINEAR)
        bgr = np.ascontiguousarray(np.asarray(im)[:, :, ::-1])
        h, w = bgr.shape[:2]
        self.detector.setInputSize((w, h))
        _, found = self.detector.detect(bgr)
        out = []
        for row in ([] if found is None else found):
            x, y, fw, fh = (float(v) for v in row[:4])
            if min(fw, fh) < MIN_FACE:
                continue
            feat = self.recognizer.feature(self.recognizer.alignCrop(bgr, row))[0]
            feat = feat / max(float(np.linalg.norm(feat)), 1e-12)
            out.append({
                "box": (max(0.0, x / w), max(0.0, y / h), min(1.0, fw / w), min(1.0, fh / h)),
                "score": float(row[-1]),
                "embedding": feat.astype(np.float32),
            })
        return out


# --- storage ------------------------------------------------------------------
def ensure_tables(db) -> None:
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS faces (
            id INTEGER PRIMARY KEY, image_id INTEGER, x REAL, y REAL, w REAL, h REAL,
            score REAL, embedding BLOB, person_id INTEGER,
            manual INTEGER DEFAULT 0,       -- you put it here (or took it out)
            rejected TEXT DEFAULT '[]'      -- people you said it is NOT
        );
        CREATE INDEX IF NOT EXISTS idx_faces_image ON faces(image_id);
        CREATE INDEX IF NOT EXISTS idx_faces_person ON faces(person_id);
        CREATE TABLE IF NOT EXISTS people (id INTEGER PRIMARY KEY, name TEXT, created REAL);
        CREATE TABLE IF NOT EXISTS faces_scanned (image_id INTEGER PRIMARY KEY);
        """
    )


def store_faces(index, image_id: int, faces: list[dict]) -> None:
    ensure_tables(index.db)
    index.db.execute("DELETE FROM faces WHERE image_id=?", (image_id,))
    for f in faces:
        x, y, w, h = f["box"]
        index.db.execute(
            "INSERT INTO faces(image_id, x, y, w, h, score, embedding) VALUES (?,?,?,?,?,?,?)",
            (image_id, x, y, w, h, f["score"], f["embedding"].tobytes()),
        )
    index.db.execute("INSERT OR IGNORE INTO faces_scanned(image_id) VALUES (?)", (image_id,))


def forget_image(db, image_id: int) -> None:
    """Delete one photo's face data (used when it's locked or deleted)."""
    ensure_tables(db)
    db.execute("DELETE FROM faces WHERE image_id=?", (image_id,))
    db.execute("DELETE FROM faces_scanned WHERE image_id=?", (image_id,))
    db.execute("DELETE FROM people WHERE id NOT IN (SELECT DISTINCT person_id FROM faces"
               " WHERE person_id IS NOT NULL)")


def forget_all(index) -> int:
    ensure_tables(index.db)
    n = index.db.execute("SELECT COUNT(*) FROM faces").fetchone()[0]
    index.db.executescript("DELETE FROM faces; DELETE FROM people; DELETE FROM faces_scanned;")
    index.commit()
    index.db.execute("VACUUM")  # rewrite the file so deleted face data isn't left behind
    return n


def unscanned(index) -> list[tuple[int, str]]:
    ensure_tables(index.db)
    return index.db.execute(
        "SELECT id, dest FROM images WHERE action IN ('copied','moved') AND id NOT IN"
        " (SELECT image_id FROM faces_scanned) ORDER BY id").fetchall()


def _live_faces(db):
    return db.execute(
        "SELECT f.id, f.embedding, f.person_id, f.manual, f.rejected, f.score, f.w * f.h"
        " FROM faces f JOIN images i ON i.id = f.image_id"
        " WHERE i.action IN ('copied','moved')").fetchall()


def group_faces(index) -> dict:
    """Give every face a person. Stable: faces already grouped stay put.

    1. New faces join the closest existing person (>= SAME_PERSON), unless you
       said they're not that person.
    2. The rest are grouped with each other; groups of 2+ become new people.
    3. Groups whose average faces are very close (>= MERGE_GROUPS) and that
       you haven't named differently are merged.
    """
    ensure_tables(index.db)
    db = index.db
    rows = _live_faces(db)
    if not rows:
        return {"people": 0, "new_people": 0, "grouped": 0}
    emb = {r[0]: np.frombuffer(r[1], dtype=np.float32) for r in rows}
    person = {r[0]: r[2] for r in rows}
    manual = {r[0]: bool(r[3]) for r in rows}
    rejected = {r[0]: set(json.loads(r[4] or "[]")) for r in rows}
    quality = {r[0]: r[5] * r[6] for r in rows}

    def centroids():
        groups: dict[int, list[int]] = {}
        for fid, pid in person.items():
            if pid is not None:
                groups.setdefault(pid, []).append(fid)
        cents = {}
        for pid, fids in groups.items():
            c = np.mean([emb[f] for f in fids], axis=0)
            cents[pid] = c / max(float(np.linalg.norm(c)), 1e-12)
        return cents

    loose = sorted((f for f in person if person[f] is None and not manual[f]),
                   key=lambda f: -quality[f])
    cents = centroids()
    assigned = 0
    # 1. join existing people
    still = []
    for f in loose:
        best, best_sim = None, SAME_PERSON
        for pid, c in cents.items():
            if pid in rejected[f]:
                continue
            s = float(emb[f] @ c)
            if s >= best_sim:
                best, best_sim = pid, s
        if best is None:
            still.append(f)
        else:
            person[f] = best
            db.execute("UPDATE faces SET person_id=? WHERE id=?", (best, f))
            assigned += 1
    # 2. group the rest among themselves (best-quality faces seed the groups)
    clusters: list[list[int]] = []
    for f in still:
        best, best_sim = None, SAME_PERSON
        for i, members in enumerate(clusters):
            c = np.mean([emb[m] for m in members], axis=0)
            s = float(emb[f] @ (c / max(float(np.linalg.norm(c)), 1e-12)))
            if s >= best_sim:
                best, best_sim = i, s
        if best is None:
            clusters.append([f])
        else:
            clusters[best].append(f)
    new_people = 0
    for members in clusters:
        if len(members) < 2:
            continue  # one face alone isn't a group (yet)
        cur = db.execute("INSERT INTO people(name, created) VALUES (NULL, ?)", (time.time(),))
        for m in members:
            person[m] = cur.lastrowid
            db.execute("UPDATE faces SET person_id=? WHERE id=?", (cur.lastrowid, m))
        new_people += 1
        assigned += len(members)
    # 3. merge unnamed groups that are clearly the same person
    names = dict(db.execute("SELECT id, name FROM people").fetchall())
    merged = True
    while merged:
        merged = False
        cents = centroids()
        pids = sorted(cents)
        for i, a in enumerate(pids):
            for b in pids[i + 1:]:
                if names.get(a) and names.get(b) and names[a] != names[b]:
                    continue  # you named them as different people
                if float(cents[a] @ cents[b]) >= MERGE_GROUPS:
                    keep, drop = (a, b) if names.get(a) or not names.get(b) else (b, a)
                    merge_people(index, keep, drop, commit=False)
                    for f, p in person.items():
                        if p == drop:
                            person[f] = keep
                    names.pop(drop, None)
                    merged = True
                    break
            if merged:
                break
    index.commit()
    total = db.execute("SELECT COUNT(*) FROM people").fetchone()[0]
    return {"people": total, "new_people": new_people, "grouped": assigned}


# --- your corrections ----------------------------------------------------------
def name_person(index, person_id: int, name: str | None) -> None:
    name = (name or "").strip()[:80] or None
    if name and any(ord(c) < 32 for c in name):
        raise ValueError("Names can't contain control characters.")
    if index.db.execute("SELECT 1 FROM people WHERE id=?", (person_id,)).fetchone() is None:
        raise KeyError(person_id)
    other = index.db.execute("SELECT id FROM people WHERE name=? AND id!=?",
                             (name, person_id)).fetchone() if name else None
    if other:
        merge_people(index, other[0], person_id)  # same name: they're the same person
    else:
        index.db.execute("UPDATE people SET name=? WHERE id=?", (name, person_id))
        index.commit()


def merge_people(index, keep: int, drop: int, commit: bool = True) -> None:
    if keep == drop:
        return
    for pid in (keep, drop):
        if index.db.execute("SELECT 1 FROM people WHERE id=?", (pid,)).fetchone() is None:
            raise KeyError(pid)
    index.db.execute("UPDATE faces SET person_id=? WHERE person_id=?", (keep, drop))
    keep_name = index.db.execute("SELECT name FROM people WHERE id=?", (keep,)).fetchone()[0]
    if not keep_name:
        drop_name = index.db.execute("SELECT name FROM people WHERE id=?", (drop,)).fetchone()[0]
        index.db.execute("UPDATE people SET name=? WHERE id=?", (drop_name, keep))
    index.db.execute("DELETE FROM people WHERE id=?", (drop,))
    if commit:
        index.commit()


def not_this_person(index, face_id: int) -> None:
    """Take a face out of its group and never put it back there."""
    row = index.db.execute("SELECT person_id, rejected FROM faces WHERE id=?",
                           (face_id,)).fetchone()
    if row is None:
        raise KeyError(face_id)
    pid, rej = row
    rejected = set(json.loads(rej or "[]"))
    if pid is not None:
        rejected.add(pid)
    index.db.execute("UPDATE faces SET person_id=NULL, manual=1, rejected=? WHERE id=?",
                     (json.dumps(sorted(rejected)), face_id))
    index.db.execute("DELETE FROM people WHERE id NOT IN (SELECT DISTINCT person_id FROM faces"
                     " WHERE person_id IS NOT NULL)")
    index.commit()


# --- reading ---------------------------------------------------------------------
# A face that was cropped away is remembered (the original is kept), but not shown.
IN_PHOTO = "f.x + f.w / 2 BETWEEN 0 AND 1 AND f.y + f.h / 2 BETWEEN 0 AND 1"


def list_people(index) -> list[dict]:
    ensure_tables(index.db)
    out = []
    for pid, name in index.db.execute("SELECT id, name FROM people").fetchall():
        rows = index.db.execute(
            "SELECT f.id, f.image_id, f.score * f.w * f.h FROM faces f JOIN images i"
            f" ON i.id = f.image_id WHERE f.person_id=? AND i.action IN ('copied','moved') AND {IN_PHOTO}",
            (pid,)).fetchall()
        if not rows:
            continue
        cover = max(rows, key=lambda r: r[2])[0]
        out.append({"id": pid, "name": name, "photos": len({r[1] for r in rows}),
                    "cover_face": cover})
    out.sort(key=lambda p: (p["name"] is None, -p["photos"], (p["name"] or "").lower()))
    return out


def person_photos(index, person_id: int) -> list[tuple[int, int]]:
    """(image_id, face_id) for each photo of this person."""
    return index.db.execute(
        "SELECT f.image_id, MIN(f.id) FROM faces f JOIN images i ON i.id = f.image_id"
        f" WHERE f.person_id=? AND i.action IN ('copied','moved') AND {IN_PHOTO} GROUP BY f.image_id"
        " ORDER BY i.taken DESC, f.image_id DESC", (person_id,)).fetchall()


def people_named(index, query: str) -> list[dict]:
    """People whose name contains every word of `query` ("ben", "ben okafor")."""
    from .ocr import STOPWORDS, normalize

    words = [w for w in (normalize(x) for x in query.split()) if w and w not in STOPWORDS]
    if not words:
        return []
    return [p for p in list_people(index)
            if p["name"] and all(w in normalize(p["name"]) for w in words)]


def names_by_image(db) -> dict[int, list[str]]:
    """{image_id: [names of people in it]} for search."""
    try:
        rows = db.execute(
            "SELECT f.image_id, p.name FROM faces f JOIN people p ON p.id = f.person_id"
            f" WHERE p.name IS NOT NULL AND {IN_PHOTO}").fetchall()
    except Exception:
        return {}
    out: dict[int, list[str]] = {}
    for image_id, name in rows:
        out.setdefault(image_id, []).append(name)
    return out


def face_box(db, face_id: int):
    """(image_id, x, y, w, h) of a face in a photo that's in the library."""
    return db.execute(
        "SELECT f.image_id, f.x, f.y, f.w, f.h FROM faces f JOIN images i ON i.id=f.image_id"
        f" WHERE f.id=? AND i.action IN ('copied','moved') AND {IN_PHOTO}", (face_id,)).fetchone()


def scan(index, engine: FaceEngine, progress=None, should_stop=lambda: False) -> dict:
    """Find faces in photos not scanned yet, then group them."""
    todo = unscanned(index)
    found = 0
    for n, (image_id, path) in enumerate(todo, 1):
        if should_stop():
            break
        try:
            with Image.open(path) as im:
                im.load()
                faces = engine.faces(im)
        except Exception:
            faces = []
        store_faces(index, image_id, faces)
        found += len(faces)
        if n % 20 == 0:
            index.commit()
        if progress:
            progress(n, len(todo))
    index.commit()
    result = group_faces(index)
    result.update(scanned=len(todo), faces=found)
    return result
