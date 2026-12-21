"""The folders LocalSort sorts into.

By default: the detailed folder list in taxonomy.py ("Travel/Beaches",
"Documents/Receipts", "Pets/Dogs", ...). The AI compares each photo with short
written descriptions of every folder, so adding a folder is just adding a few
words: no retraining.

You can use your own list with a JSON file, either flat:
    {"Receipts": ["a shopping receipt", "a printed bill"], "Cars": ["a car"]}
or with subfolders:
    {"Travel": {"Beaches": ["a beach"], "Cities": ["a city street"]}}
"""

from __future__ import annotations

import json
from pathlib import Path

from .taxonomy import TAXONOMY

DEFAULT_CATEGORIES: dict[str, list[str]] = {
    f"{main}/{sub}": descriptions
    for main, subs in TAXONOMY.items()
    for sub, descriptions in subs.items()
}

# Main folders whose photos are sensitive (IDs, receipts, letters…): always
# local, flagged in the index, and what --lock-sensitive encrypts.
SENSITIVE_CATEGORIES = {"Documents"}

_BAD = set('<>:"\\|?*')


def _clean(name: str) -> str:
    safe = "".join(c for c in str(name) if c not in _BAD and c != "/").strip(" .")
    if not safe:
        raise ValueError(f"folder name {name!r} is not a valid folder name")
    return safe


def load_categories(path: str | Path | None) -> dict[str, list[str]]:
    """Your folder list from a JSON file, or the default one."""
    if path is None:
        return DEFAULT_CATEGORIES
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not data:
        raise ValueError('categories file must be a JSON object, e.g. {"Cars": ["a car"]}')
    out: dict[str, list[str]] = {}
    for main, value in data.items():
        if isinstance(value, dict):
            for sub, prompts in value.items():
                out[f"{_clean(main)}/{_clean(sub)}"] = _prompts(prompts, f"{main}/{sub}")
        else:
            out[_clean(main)] = _prompts(value, main)
    return out


def _prompts(prompts, name: str) -> list[str]:
    if isinstance(prompts, str):
        prompts = [prompts]
    if not prompts or not all(isinstance(p, str) for p in prompts):
        raise ValueError(f"folder {name!r} needs a list of short descriptions")
    return list(prompts)
