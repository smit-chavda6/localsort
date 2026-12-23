"""Is there a newer LocalSort? Asked only when you press the button.

The app itself can't reach the internet (localsort/privacy.py), so a separate
`localsort setup --check-update` process asks GitHub for the newest release and ends.
It sends nothing about you: no name, no number, not even the version you have.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request

LATEST = "https://api.github.com/repos/smit-chavda6/localsort/releases/latest"
WEBSITE = "https://localsort.vercel.app/#download"


def numbers(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", version)[:3])


def newest() -> str:
    """The version number of the newest release. Uses the internet."""
    from .setup_model import _trusted

    req = urllib.request.Request(LATEST, headers={"User-Agent": "localsort", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=15, context=_trusted()) as r:
        tag = str(json.loads(r.read(2_000_000))["tag_name"])
    if not re.fullmatch(r"v?\d+\.\d+\.\d+", tag):
        raise ValueError("unexpected answer")
    return tag.lstrip("v")


def from_store() -> bool:
    """Installed from the Microsoft Store, which updates it by itself."""
    return sys.platform == "win32" and "\\windowsapps\\" in sys.executable.lower()
