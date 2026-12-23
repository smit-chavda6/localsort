"""Save the fingerprints of the built-in folder descriptions.

Run after changing a description (taxonomy.py, discover.py) or a template:
    python packaging/make_phrases.py [model folder]
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from localsort.categories import DEFAULT_CATEGORIES
from localsort.discover import idea_folders
from localsort.model import EMBED_MODEL, PHRASES_FILE, ImageModel
from localsort.taxonomy import TEMPLATES, phrases

model = ImageModel(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
texts = sorted({d for ds in [*DEFAULT_CATEGORIES.values(), *idea_folders().values()] for d in ds})
vectors = np.stack([model.embed_text(phrases(t)).mean(axis=0) for t in texts])
vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
PHRASES_FILE.parent.mkdir(exist_ok=True)
np.savez_compressed(PHRASES_FILE, model=EMBED_MODEL, templates=np.array(TEMPLATES),
                    texts=np.array(texts), vectors=vectors.astype(np.float16))
print(f"{len(texts)} descriptions, {PHRASES_FILE.stat().st_size / 1024:.0f} KB")
