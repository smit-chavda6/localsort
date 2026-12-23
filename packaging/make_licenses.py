"""Gather the licence texts the installers must carry into packaging/build/licenses.

Takes them from the packages installed right now, so the list always matches
what gets packed. Run before pyinstaller (the recipe does it itself).
"""

import importlib.metadata as metadata
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAMES = re.compile(r"(^|/)(licen[cs]es?|copying|notice|authors|thirdpartynotices)[^/]*$", re.I)


def gather(out: Path) -> int:
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    shutil.copy(ROOT / "LICENSE", out / "LocalSort-LICENSE.txt")
    shutil.copy(ROOT / "THIRD_PARTY.md", out / "THIRD_PARTY.md")
    shutil.copy(ROOT / "localsort" / "data" / "SOURCES.txt", out / "data-SOURCES.txt")
    for text in (ROOT / "packaging" / "licenses").glob("*.txt"):
        shutil.copy(text, out / text.name)
    python = [Path(sys.base_prefix) / "LICENSE.txt", *Path(sys.base_prefix).glob("lib/python3*/LICENSE.txt")]
    for text in python:
        if text.is_file():
            shutil.copy(text, out / "Python-LICENSE.txt")
    count = 0
    for dist in metadata.distributions():
        name = dist.metadata["Name"]
        for f in dist.files or []:
            path = Path(dist.locate_file(f))
            if NAMES.search(str(f).replace("\\", "/")) and path.suffix.lower() not in (".py", ".pyc") and path.is_file():
                target = out / f"{name}-{dist.version}"
                target.mkdir(exist_ok=True)
                kept = target / path.name
                n = 2
                while kept.exists():
                    kept = target / f"{path.stem}-{n}{path.suffix}"
                    n += 1
                shutil.copy(path, kept)
                count += 1
    return count


if __name__ == "__main__":
    print(gather(ROOT / "packaging" / "build" / "licenses"), "licence texts gathered")
