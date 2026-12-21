"""When are two photos really the same photo?

Two checks must agree (measured on 216 real photos, 23,220 different pairs, and
270 edited copies: cropped, brightened, shrunk, re-saved and shaky):

- MEANING: the AI fingerprints are alike. On its own this pairs different
  photos of the same kind of thing: two beaches score up to 0.96.
- PIXELS: the 16 x 16 colour signatures are alike. On its own this pairs
  near-blank pages: two white web pages score 0.994.

Rule: meaning >= 0.75 and pixels >= 0.85, or (a shaky or blurred copy, whose
meaning drops while its pixels barely change) meaning >= 0.55 and
pixels >= 0.996. It caught 94% of the edited copies and paired 0 of the
23,220 different pairs.
"""

from __future__ import annotations

MEANING = 0.75
PIXELS = 0.85
SHAKY_MEANING = 0.55
SHAKY_PIXELS = 0.996
CANDIDATE = SHAKY_MEANING  # pairs below this meaning score are never the same photo


def same_photo(meaning: float, pixels: float) -> bool:
    return (meaning >= MEANING and pixels >= PIXELS) or (
        meaning >= SHAKY_MEANING and pixels >= SHAKY_PIXELS)
