"""Download the AI model that sorts photos into packaging/build/models, to ship inside the app.

Run at build time (GitHub Actions). The files are checked against the same
pinned SHA-256 checksums LocalSort itself uses. Face grouping (~40 MB) and the
AI-picture check (~180 MB) aren't shipped: the app fetches them when asked to.
"""

import shutil
from pathlib import Path

from localsort.setup_model import download_model

out = Path(__file__).resolve().parent / "build" / "models"
for old in ("faces", "ai-check"):  # from builds before 0.19
    shutil.rmtree(out / old, ignore_errors=True)
download_model(out / "siglip-base-p16", parts=("model",))
print("Model ready in", out)
