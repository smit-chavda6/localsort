"""Point the website and the README at a release that has just come out:

    python packaging/after_release.py 0.22.0 259 469

The numbers are the sizes of the Windows and Linux files in MB. Run it only once the
files are on GitHub, because the download buttons change with it.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
version, windows, linux = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
files = {"windows": f"LocalSort-Setup-{version}.exe", "linux": f"LocalSort-x86_64-{version}.AppImage"}

page = ROOT / "website/src/data/release.json"
repo = json.loads(page.read_text("utf-8"))["repo"]
page.write_text(f"""{{
  "version": "{version}",
  "repo": "{repo}",
  "windows": {{ "file": "{files['windows']}", "mb": {windows} }},
  "linux": {{ "file": "{files['linux']}", "mb": {linux} }}
}}
""", "utf-8")

readme = ROOT / "README.md"
text = readme.read_text("utf-8")
for name in files.values():
    end = re.escape(name.rsplit(".", 1)[1])
    text, n = re.subn(rf"{re.escape(repo)}/releases/download/v[^/]+/[^\"]+\.{end}(?=\")", f"{repo}/releases/download/v{version}/{name}", text)
    if n != 1:
        sys.exit(f"README.md: expected one link to a .{end} file, found {n}")
readme.write_text(text, "utf-8")
print("Now at", version)
