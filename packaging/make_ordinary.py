"""Make localsort/data/ordinary.npz: what ordinary photos look like.

    python packaging/make_ordinary.py fingerprints.npz

fingerprints.npz holds n (file names, "kind_12.jpg") and e (their fingerprints)
from the labelled photos also used by make_tuning.py. Every four photos of one
kind become one average, so no single photo can be recognised in it. Learning from
your own folders (localsort/taught.py) compares with these: without them, a folder
of your boats would pull in every lake."""

import random
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from localsort.model import EMBED_MODEL  # noqa: E402

with np.load(sys.argv[1], allow_pickle=False) as z:
    names, e = z["n"], z["e"].astype(np.float32)
kinds: dict[str, list[int]] = {}
for i, n in enumerate(names):
    kind = "face" if str(n).startswith("face_") else re.sub(r"_[a-z]*\d+\..*", "", str(n))
    kinds.setdefault(kind, []).append(i)
rng, out = random.Random(9), []
for kind in sorted(kinds):
    ids = kinds[kind]
    rng.shuffle(ids)
    out += [e[ids[k:k + 4]].mean(0) for k in range(0, len(ids), 4) if len(ids[k:k + 4]) >= 2]
centre = e.mean(0)
v = np.stack(out) - centre
v /= np.linalg.norm(v, axis=1, keepdims=True)
np.savez_compressed(ROOT / "localsort" / "data" / "ordinary.npz", model=EMBED_MODEL, centre=centre.astype(np.float32),
                    photos=np.round(v / np.abs(v).max() * 127).astype(np.int8))
print(len(v), "averages")
