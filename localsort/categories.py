"""Default categories.

Each category has several text descriptions. The CLIP model compares an image
to these descriptions, so adding a new category is just adding a few lines here
(or in your own categories.json); no retraining needed.
"""

from __future__ import annotations

import json
from pathlib import Path

DEFAULT_CATEGORIES: dict[str, list[str]] = {
    "People": [
        "a photo of a person",
        "a portrait photo of a face",
        "a group photo of friends",
        "a selfie",
        "a photo of a man",
        "a photo of a woman",
        "a photo of a child",
        "a photo of people at a party",
    ],
    "Food": [
        "a photo of food",
        "a plate of a meal",
        "a photo of a dessert",
        "a photo of a drink in a glass",
    ],
    "Documents": [
        "a scanned document with text",
        "a photo of a receipt",
        "a photo of a printed page",
        "a photo of an identity card or passport",
        "a photo of a printed form",
        "handwritten notes on paper",
    ],
    "Screenshots": [
        "a screenshot of a phone screen",
        "a screenshot of a computer screen",
        "a screenshot of a website",
        "a screenshot of a chat conversation",
    ],
    "Nature": [
        "a photo of a landscape",
        "a photo of mountains",
        "a photo of a forest",
        "a photo of flowers",
        "a photo of a sunset",
        "a photo of grass",
        "a close-up photo of plants",
        "a photo of trees",
        "a photo of the sky and clouds",
        "a photo of a garden",
        "a photo of a river or lake",
    ],
    "Pets": [
        "a photo of a dog",
        "a photo of a cat",
        "a photo of a pet animal",
        "a photo of a puppy",
        "a photo of a kitten",
        "a photo of a pet bird or fish",
    ],
    "Travel": [
        "a photo of a famous landmark",
        "a photo of a beach",
        "a photo of a city street",
        "a travel photo of a tourist place",
        "a photo of an airport or airplane",
    ],
}

# Categories whose files are treated as sensitive: they are always kept local
# (everything is local in v1) and are flagged in the index for future
# locked-folder support.
SENSITIVE_CATEGORIES = {"Documents"}


def load_categories(path: str | Path | None) -> dict[str, list[str]]:
    """Load categories from a JSON file of {"Name": ["prompt", ...]}, or defaults."""
    if path is None:
        return DEFAULT_CATEGORIES
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not data:
        raise ValueError("categories file must be a JSON object: {\"Name\": [\"prompt\", ...]}")
    out: dict[str, list[str]] = {}
    for name, prompts in data.items():
        if isinstance(prompts, str):
            prompts = [prompts]
        if not prompts or not all(isinstance(p, str) for p in prompts):
            raise ValueError(f"category {name!r} needs a list of text descriptions")
        safe = "".join(c for c in name if c not in '<>:"/\\|?*').strip()
        if not safe:
            raise ValueError(f"category name {name!r} is not a valid folder name")
        out[safe] = list(prompts)
    return out
