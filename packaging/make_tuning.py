"""Learn small corrections to the folder scores from labelled photos.

    python packaging/make_tuning.py photos.npz labels.json [model folder]
photos.npz: n = names, e = fingerprints (ImageModel.embed_images).
labels.json: {name: {"ok": [folders a person would call right], "split": "train" or other}}.
Only "train" photos are used; keep the rest to check the result. Which photo sets
were used is in localsort/data/SOURCES.txt; no photo is stored, only one vector
per folder. Every folder needs examples of what surrounds it too: tuned on scenery
alone, it filed wolves under Fields.
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from localsort import model as m
from localsort.categories import DEFAULT_CATEGORIES
from localsort.discover import MARGIN, idea_folders

SCALE, KEEP_SMALL, STEPS, FEWEST = 90.0, 0.1, 150, 8

m.known_tuning = lambda: None  # start from the words alone
data, labels = np.load(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text())
use = [i for i, n in enumerate(data["n"]) if labels[n]["split"] == "train"]
photos = data["e"][use].astype(np.float32)
folders = {**DEFAULT_CATEGORIES, **{k: v for k, v in idea_folders().items() if k not in DEFAULT_CATEGORIES}}
sorter = m.Classifier(folders, model=m.ImageModel(Path(sys.argv[3]) if len(sys.argv) > 3 else None))
right = np.zeros((len(use), len(folders)), np.float32)
for row, i in enumerate(use):
    for folder in labels[data["n"][i]]["ok"]:
        right[row, sorter.names.index(folder)] = 1
count = right.sum(axis=0)
learn = count >= FEWEST
words = sorter.folder_similarities(photos) - MARGIN * np.array([n not in DEFAULT_CATEGORIES for n in sorter.names])
centre = photos.mean(axis=0)
x = photos - centre
# Every folder counts about equally, however many photos it has.
weight = (right / np.maximum(1, count) ** 0.5).sum(axis=1) / right.sum(axis=1)
weight /= weight.sum()
shift = np.zeros((x.shape[1], len(folders)), np.float32)
m1, m2 = np.zeros_like(shift), np.zeros_like(shift)
for t in range(1, STEPS + 1):  # softmax regression on "any right folder", with Adam
    logits = SCALE * (words + x @ shift)
    p = np.exp(logits - logits.max(axis=1, keepdims=True))
    p /= p.sum(axis=1, keepdims=True)
    q = p * right
    q /= q.sum(axis=1, keepdims=True) + 1e-12
    g = SCALE * x.T @ ((p - q) * weight[:, None]) + KEEP_SMALL * shift
    g[:, ~learn] = 0
    m1, m2 = 0.9 * m1 + 0.1 * g, 0.99 * m2 + 0.01 * g * g
    rate = 0.003 * min(1, (STEPS - t + 1) / 60)
    shift -= rate * (m1 / (1 - 0.9 ** t)) / (np.sqrt(m2 / (1 - 0.99 ** t)) + 1e-8)
k = np.flatnonzero(learn)
np.savez_compressed(m.TUNING_FILE, model=m.EMBED_MODEL, centre=centre.astype(np.float32),
                    folders=np.array([sorter.names[i] for i in k]), shift=shift[:, k].T.astype(np.float16),
                    photos=count[k].astype(int))
print(f"{len(k)} folders tuned from {len(use)} photos")
