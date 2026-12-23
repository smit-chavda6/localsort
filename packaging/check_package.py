"""Check a packaged LocalSort works: run with the app's localsort-cli path.

    python packaging/check_package.py dist/LocalSort/localsort-cli

Makes a few pictures, sorts them with the packaged app (using its built-in
model, with a fresh home folder so nothing can come from elsewhere), and checks
they were filed and that the privacy guard blocks the network. Then lets the app
download the two parts that aren't built in, and uses them.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

cli = Path(sys.argv[1]).resolve()
work = Path(tempfile.mkdtemp())
home = work / "home"
photos = work / "photos"
library = work / "library"
for d in (home, photos):
    d.mkdir()

# A document-like picture with text, a sunset-ish gradient and a plain colour.
doc = Image.new("RGB", (900, 1200), "white")
draw = ImageDraw.Draw(doc)
for i in range(18):
    draw.text((60, 60 + i * 60), f"INVOICE line {i}: item {i * 7} quantity {i} total {i * 3}.99", fill="black")
doc.save(photos / "receipt.png")
sky = Image.new("RGB", (640, 480))
for y in range(480):
    ImageDraw.Draw(sky).line([(0, y), (640, y)], fill=(255, 140 + y // 8, 60 + y // 4))
sky.save(photos / "sky.jpg")
Image.new("RGB", (300, 300), (30, 120, 40)).save(photos / "green.jpg")

env = dict(os.environ, HOME=str(home), USERPROFILE=str(home))
env.pop("LOCALSORT_HOME", None)


def run(*args):
    r = subprocess.run([str(cli), *args], env=env, capture_output=True, text=True, timeout=900)
    print(r.stdout[-3000:])
    if r.returncode != 0:
        print(r.stderr[-3000:])
        raise SystemExit(f"FAILED: localsort {' '.join(args)} (exit {r.returncode})")
    return r.stdout


texts = next(cli.parent.rglob("licenses/THIRD_PARTY.md")).parent
for name in ("LocalSort-LICENSE.txt", "GPL-3.txt", "GPL-2.txt", "LGPL-3.txt", "Apache-2.0.txt"):
    assert (texts / name).is_file(), f"licence text missing: {name}"
for part in ("onnxruntime", "pillow_heif", "numpy", "cryptography") + (() if os.name == "nt" else ("PyQt6",)):
    assert any(p.name.lower().replace("-", "_").startswith(part.lower() + "_") for p in texts.iterdir() if p.is_dir()), part

out = run("privacy-check")
assert "All network access is blocked." in out, out
run("sort", str(photos), str(library))
assert not (home / ".localsort" / "models").exists(), "sorting tried to download a model"
sorted_files = [p for p in library.rglob("*") if p.is_file() and ".localsort" not in p.parts]
assert len(sorted_files) == 3, sorted_files
assert any("Documents" in p.parts or "Screenshots" in p.parts for p in sorted_files), sorted_files
# The update button's question. GitHub limits how often the build machines may ask (403, 429).
r = subprocess.run([str(cli), "setup", "--check-update"], env=env, capture_output=True, text=True, timeout=120)
print(r.stdout, r.stderr[-1500:])
assert '"latest"' in r.stdout or any(x in r.stdout + r.stderr for x in ("403", "429")), "the update check failed"
# The parts that are only downloaded when asked for.
run("setup", "--part", "faces")
run("setup", "--part", "ai")
run("faces", str(library))
# The AI-picture check: a file that says so, and one the detector has to look at.
from PIL.PngImagePlugin import PngInfo  # noqa: E402

note = PngInfo()
note.add_text("parameters", "a cat\nSteps: 20, Sampler: Euler a, CFG scale: 7, Seed: 1")
sky.save(work / "marked.png", pnginfo=note)
out = run("ai-check", str(work / "marked.png"), str(photos / "sky.jpg"))
assert "made with AI, the file itself says" in out and out.count("% AI)") == 2, out
print("Smoke test passed:", *[p.relative_to(library) for p in sorted_files], sep="\n  ")
