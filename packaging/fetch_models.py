"""Download the AI models into packaging/build/models, to ship inside the app.

Run at build time (GitHub Actions). The files are checked against the same
pinned SHA-256 checksums LocalSort itself uses.
"""

from pathlib import Path

from localsort.setup_model import download_model

out = Path(__file__).resolve().parent / "build" / "models"
download_model(out / "siglip-base-p16", faces_dir=out / "faces", ai_dir=out / "ai-check")
print("Models ready in", out)
