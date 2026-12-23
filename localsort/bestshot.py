"""Best shot: of several photos of the same moment, which one to keep?

Photos taken within a minute of each other that look alike are put side by side.
For each, LocalSort looks at how sharp it is (on the faces, if there are any) and
whether everyone's eyes are open. It only suggests: you decide what goes.

Two small models ship with the app (localsort/data/eyes):
- YuNet finds faces and where the eyes are (MIT licence).
- OCEC tells open eyes from closed ones (MIT licence).
Nothing here can recognise a person, and no picture of a face is stored.

Measured: on 150 pictures with closed eyes it noticed 90%. But of 1,297 real face
photos it called 3% closed, and about half of those eyes were open, often ones
that are narrow by nature. So one photo is never judged alone: eyes count as
closed only if the same face, in another shot of the moment, is clearly open.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from .organizer import LIVE
from .quality import pixel_similarity

EYES = Path(__file__).parent / "data" / "eyes"
APART = 60  # seconds between one shot and the next
MEANING, PIXELS = 0.86, 0.5  # how alike they must be (see similarity.py for the strict rule)
MOST = 40  # shots in one moment
SIDE = 1600  # photos are looked at in this size
CLOSED, OPEN = 0.2, 0.8
AS_SHARP = 0.8  # this close to the sharpest is just as sharp
VERSION = 1

_lock = threading.Lock()
_shared: "Judge | None" = None
# The eye, and the same a little higher, lower and to each side: it's found by
# a model that can be a few pixels off.
_SHIFTS = ((0, 0), (0, 0.2), (0, -0.2), (0.15, 0), (-0.15, 0))


class Judge:
    def __init__(self):
        import cv2
        import onnxruntime as ort

        self._cv2 = cv2
        self._faces = cv2.FaceDetectorYN.create(str(EYES / "find_faces.onnx"), "", (320, 320), 0.8, 0.3, 200)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        self._eyes = ort.InferenceSession(str(EYES / "open_eyes.onnx"), opts, providers=["CPUExecutionProvider"])

    def _find(self, bgr):
        self._faces.setInputSize((bgr.shape[1], bgr.shape[0]))
        _, found = self._faces.detect(bgr)
        return [] if found is None else list(found)

    def _open(self, bgr, face) -> float | None:
        """0 closed to 1 open; None if the eyes are too small to tell."""
        cv2 = self._cv2
        x, y, w, h = (float(v) for v in face[:4])
        if float(np.linalg.norm(face[6:8] - face[4:6])) < 24:
            return None
        # Look again at just this face: it puts the eyes more exactly.
        side, k = 320, 320 / (1.6 * max(w, h))
        m = np.array([[k, 0, side / 2 - k * (x + w / 2)], [0, k, side / 2 - k * (y + h / 2)]], np.float32)
        src = cv2.GaussianBlur(bgr, (0, 0), 0.5 / k) if k < 0.5 else bgr
        close = cv2.warpAffine(src, m, (side, side), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        again = self._find(close)
        if again:
            bgr, face = close, max(again, key=lambda f: f[2] * f[3])
        a, b = face[4:6], face[6:8]
        if a[0] > b[0]:
            a, b = b, a
        d = float(np.linalg.norm(b - a))
        turn = np.arctan2(b[1] - a[1], b[0] - a[0])
        s = 0.5 * d / 40
        ca, sa = np.cos(turn) * s, np.sin(turn) * s
        soft = cv2.GaussianBlur(bgr, (0, 0), 0.5 * s) if s > 1 else bgr
        cuts = []
        for c in (a, b):
            for dx, dy in _SHIFTS:
                u, v = 20 - dx * 40, 12 - dy * 24
                m = np.array([[ca, -sa, c[0] - ca * u + sa * v], [sa, ca, c[1] - sa * u - ca * v]], np.float32)
                cuts.append(cv2.warpAffine(soft, m, (40, 24), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                           borderMode=cv2.BORDER_REPLICATE))
        x = np.stack(cuts)[..., ::-1].transpose(0, 3, 1, 2).astype(np.float32) / 255
        # One open eye is enough: the other may be turned away, or winking.
        return float(self._eyes.run(None, {"images": x})[0].max())

    def look(self, img: Image.Image) -> dict:
        """{"faces": [[x, y, width, open or None]], "detail": how sharp}, in fractions
        of the photo, biggest face first."""
        im = ImageOps.exif_transpose(img).convert("RGB")
        im.thumbnail((SIDE, SIDE), Image.LANCZOS)
        bgr = np.ascontiguousarray(np.asarray(im)[:, :, ::-1])
        H, W = bgr.shape[:2]
        faces = sorted(self._find(bgr), key=lambda f: -f[2] * f[3])
        if faces:  # people passing by in the background don't count
            faces = [f for f in faces if f[2] * f[3] >= 0.2 * faces[0][2] * faces[0][3]][:12]
        lap = self._cv2.Laplacian(self._cv2.cvtColor(bgr, self._cv2.COLOR_BGR2GRAY).astype(np.float32),
                                  self._cv2.CV_32F)
        parts = []
        for x, y, w, h in (f[:4] for f in faces):
            cut = lap[max(0, int(y)):int(y + h), max(0, int(x)):int(x + w)]
            if cut.size > 400:
                parts.append(float(cut.var()))
        if not parts:
            tiles = [lap[i * H // 6:(i + 1) * H // 6, j * W // 6:(j + 1) * W // 6].var()
                     for i in range(6) for j in range(6)]
            parts = sorted(map(float, tiles))[-6:]
        return {"v": VERSION, "detail": round(float(np.mean(parts)), 2),
                "faces": [[round(float((f[0] + f[2] / 2) / W), 4), round(float((f[1] + f[3] / 2) / H), 4),
                           round(float(f[2] / W), 4), None if o is None else round(o, 3)]
                          for f in faces for o in (self._open(bgr, f),)]}


def shared() -> Judge:
    global _shared
    if _shared is None:
        _shared = Judge()
    return _shared


# --- moments ---------------------------------------------------------------------
def moments(index) -> list[list[int]]:
    """Photos of the same moment: [[ids, in the order they were taken]]."""
    from .model import EMBED_MODEL

    rows = index.db.execute(
        "SELECT id, taken, embedding, pixsig, width, height FROM images"
        f" WHERE {LIVE} AND dated='photo' AND taken IS NOT NULL AND embedding IS NOT NULL AND embed_model=?"
        " AND edited IS NULL ORDER BY taken, id", (EMBED_MODEL,)).fetchall()
    ignored = index.not_duplicate_pairs()
    out, run, last = [], [], None

    def close():
        if len(run) > 1:
            out.extend(_alike(run, ignored))

    for r in rows:
        try:
            at = datetime.fromisoformat(r[1]).replace(tzinfo=None)
        except ValueError:
            continue
        if last is not None and (at - last).total_seconds() > APART:
            close()
            run = []
        run.append(r)
        last = at
    close()
    return out


def _alike(run: list, ignored: set) -> list[list[int]]:
    """Photos in a run that show the same thing. Each is compared with the last few of a
    group, so a slow pan doesn't join its two ends."""
    vectors = {}
    for i, _, e, *_ in run:
        v = np.frombuffer(e, dtype=np.float32)
        vectors[i] = v / max(float(np.linalg.norm(v)), 1e-12)
    groups: list[list] = []
    for r in run:
        for g in groups:
            near = g[-3:]
            if len(g) < MOST and all(
                    vectors[r[0]].shape == vectors[o[0]].shape
                    and float(vectors[r[0]] @ vectors[o[0]]) >= MEANING
                    and pixel_similarity(r[3], o[3]) >= PIXELS
                    # The same second in another size is a copy, not another shot.
                    and (r[1] != o[1] or sorted((r[4] or 0, r[5] or 0)) == sorted((o[4] or 0, o[5] or 0)))
                    and (min(r[0], o[0]), max(r[0], o[0])) not in ignored for o in near):
                g.append(r)
                break
        else:
            groups.append([r])
    return [[r[0] for r in g] for g in groups if len(g) > 1]


# --- which is best ----------------------------------------------------------------
def closed_eyes(looks: dict[int, dict]) -> set[int]:
    """Photos where someone's eyes are closed who has them open in another of these."""
    tracks: list[list[tuple[int, list]]] = []
    for image_id, look in looks.items():
        for f in look["faces"]:
            if f[3] is None:
                continue
            for t in tracks:
                g = t[-1][1]
                if t[-1][0] != image_id and abs(f[0] - g[0]) < g[2] and abs(f[1] - g[1]) < 1.3 * g[2] \
                        and 0.6 < f[2] / max(g[2], 1e-6) < 1.6:
                    t.append((image_id, f))
                    break
            else:
                tracks.append([(image_id, f)])
    return {i for t in tracks if max(f[3] for _, f in t) >= OPEN for i, f in t if f[3] <= CLOSED}


def rank(items: list[dict]) -> tuple[int, dict[int, list[str]]]:
    """(the photo to keep, what's worth knowing about each: eyes | soft | sharpest)."""
    looks = {i["id"]: i["judged"] for i in items if i["judged"]}
    shut = closed_eyes(looks) if len(looks) > 1 else set()
    most = max((look["detail"] for look in looks.values()), default=0.0)
    big = max((i["width"] or 0) * (i["height"] or 0) for i in items) or 1
    notes: dict[int, list[str]] = {i["id"]: [] for i in items}

    def score(i):
        look = looks.get(i["id"])
        share = look["detail"] / most if look and most else 1.0
        return ((i["width"] or 0) * (i["height"] or 0) >= 0.6 * big, i["id"] not in shut,
                share >= AS_SHARP, i["favourite"], round(share, 2), i["size"] or 0, -i["id"])

    for i in items:
        look = looks.get(i["id"])
        if i["id"] in shut:
            notes[i["id"]].append("eyes")
        if look and most and look["detail"] < 0.5 * most:
            notes[i["id"]].append("soft")
        elif look and look["detail"] == most and len(looks) > 1:
            notes[i["id"]].append("sharpest")
    return max(items, key=score)["id"], notes


def judge(index, image_id: int, path: str, lock) -> None:
    with _lock, Image.open(path) as im:
        if im.format == "JPEG":
            im.draft("RGB", (SIDE, SIDE))
        look = shared().look(im)
    with lock:
        index.db.execute(f"UPDATE images SET judged=? WHERE id=? AND {LIVE}", (json.dumps(look), image_id))
        index.commit()
