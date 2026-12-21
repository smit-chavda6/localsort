"""On-device text reading (OCR) for documents, receipts and screenshots.

Uses RapidOCR (PaddleOCR models converted to ONNX, Apache-2.0). The models ship
inside the Python package, so nothing is downloaded, and it runs on the same
ONNX Runtime as the categorizer, with the network blocked.

The text it finds is stored only in your library's local index, so you can
search it. Text from IDs and receipts can be sensitive: it never leaves the
index file on your disk.
"""

from __future__ import annotations

import threading
import unicodedata

import numpy as np
from PIL import Image, ImageOps

# Categories read automatically during sorting. Others: `localsort ocr --all`.
OCR_CATEGORIES = {"Documents", "Screenshots"}
MAX_SIDE = 2000  # larger photos are scaled down first; text stays readable, OCR stays fast
MIN_SCORE = 0.5  # drop text the engine isn't confident about


def available() -> bool:
    try:
        import rapidocr_onnxruntime  # noqa: F401

        return True
    except ImportError:
        return False


def normalize(text: str) -> str:
    """Lowercase letters and digits only, no spaces: 'Grocery Mart!' -> 'grocerymart'.

    Matching on this form means search still works when OCR drops a space,
    which happens with small fonts."""
    text = unicodedata.normalize("NFKD", text or "").lower()
    return "".join(c for c in text if c.isalnum() and not unicodedata.combining(c))


class TextReader:
    """Loads the OCR models once and reads text from images. Thread-safe."""

    def __init__(self):
        from rapidocr_onnxruntime import RapidOCR

        self._engine = RapidOCR()
        self._lock = threading.Lock()

    def read(self, img: Image.Image) -> str:
        """Text in reading order: lines top to bottom, words left to right."""
        im = ImageOps.exif_transpose(img).convert("RGB")
        im.thumbnail((MAX_SIDE, MAX_SIDE))
        arr = np.ascontiguousarray(np.asarray(im)[:, :, ::-1])  # RGB -> BGR for OpenCV
        with self._lock:
            result, _ = self._engine(arr)
        if not result:
            return ""
        boxes = []
        for box, text, score in result:
            if float(score) < MIN_SCORE or not text.strip():
                continue
            ys = [p[1] for p in box]
            xs = [p[0] for p in box]
            boxes.append((min(ys), max(ys), min(xs), text.strip()))
        # Group boxes into lines: a box joins a line when it overlaps it vertically.
        boxes.sort()
        lines: list[list] = []
        for top, bottom, left, text in boxes:
            mid = (top + bottom) / 2
            for line in lines:
                if line[0] <= mid <= line[1]:
                    line[2].append((left, text))
                    break
            else:
                lines.append([top, bottom, [(left, text)]])
        return "\n".join(" ".join(t for _, t in sorted(words)) for _, _, words in lines)


_shared: TextReader | None = None
_shared_lock = threading.Lock()


def get_reader() -> TextReader | None:
    """The shared reader, loaded on first use; None if OCR isn't installed."""
    global _shared
    if not available():
        return None
    with _shared_lock:
        if _shared is None:
            _shared = TextReader()
    return _shared


def _normalized_with_positions(text: str) -> tuple[str, list[int]]:
    """normalize(text), plus for each output character its position in `text`."""
    out, pos = [], []
    for i, ch in enumerate(text):
        for c in unicodedata.normalize("NFKD", ch).lower():
            if unicodedata.combining(c):
                continue
            if c.isalnum():
                out.append(c)
                pos.append(i)
    return "".join(out), pos


def snippet(text: str, words: list[str], context: int = 60) -> dict | None:
    """Where the search phrase (or else its first word found) appears, for highlighting.

    Returns {"before", "match", "after"} (plain strings), or None."""
    norm, pos = _normalized_with_positions(text)
    # The whole phrase first ("grocery mart" -> "GROCERYMART"), then single words.
    candidates = (["".join(words)] if len(words) > 1 else []) + list(words)
    for w in candidates:
        k = norm.find(w)
        if k >= 0:
            start, end = pos[k], pos[k + len(w) - 1] + 1
            a, b = max(0, start - context), min(len(text), end + context)
            before = text[a:start].replace("\n", " ")
            after = text[end:b].replace("\n", " ")
            return {
                "before": ("…" if a > 0 else "") + before,
                "match": text[start:end].replace("\n", " "),
                "after": after + ("…" if b < len(text) else ""),
            }
    return None


# A photo is "mostly text" (a receipt, letter, form, page or screen) when OCR
# finds at least this much. A street sign or a T-shirt slogan stays well below.
DOC_MIN_LINES = 4
DOC_MIN_CHARS = 30
# Read a photo during sorting when the AI gives Documents/Screenshots at least
# this much weight, even if it guessed something else first (receipts of food!).
# With SigLIP, real documents and screenshots got 0.50 or more on 216 labelled
# photos and other photos at most 0.10; 0.05 reads a few extra, which is cheap.
MAYBE_TEXT_SCORE = 0.05


# The other way round: a real document or screenshot always has text. When the AI
# says Documents/Screenshots but OCR finds fewer letters and digits than this, it
# was fooled (close-up portraits look like ID photos to it). Measured on 60 news
# portraits: the misfiled ones had 0 to 13 characters (a sign in the background);
# the realistic receipt, letter and boarding pass had 70 to 200+.
NOT_TEXT_MAX_CHARS = 20


def has_little_text(text: str | None) -> bool:
    return text is not None and len(normalize(text)) < NOT_TEXT_MAX_CHARS


def _main(category: str) -> str:
    return category.split("/", 1)[0]


def text_weight(scores: dict[str, float]) -> float:
    """How much the AI leans towards Documents or Screenshots (0-1)."""
    return sum(s for c, s in scores.items() if _main(c) in OCR_CATEGORIES)


def best_text_folder(scores: dict[str, float]) -> str | None:
    """The best Documents/Screenshots folder (e.g. 'Documents/Receipts')."""
    cands = {c: s for c, s in scores.items() if _main(c) in OCR_CATEGORIES}
    return max(cands, key=cands.get) if cands else None


def best_without_text_categories(scores: dict[str, float]) -> tuple[str, float] | None:
    """The AI's best guess once Documents/Screenshots are ruled out, with its
    confidence among the remaining main folders. None if nothing else is known."""
    others = {c: s for c, s in scores.items() if _main(c) not in OCR_CATEGORIES}
    total = sum(others.values())
    if not others or total <= 0:
        return None
    mains: dict[str, float] = {}
    for c, s in others.items():
        mains[_main(c)] = mains.get(_main(c), 0.0) + s
    main = max(mains, key=mains.get)
    best = max((c for c in others if _main(c) == main), key=others.get)
    return best, mains[main] / total


def looks_like_document(text: str) -> bool:
    lines = [l for l in (text or "").splitlines() if normalize(l)]
    return len(lines) >= DOC_MIN_LINES and len(normalize(text)) >= DOC_MIN_CHARS


# Filler words ignored by text search ("a cat" searches for "cat").
STOPWORDS = {
    "a", "an", "the", "of", "in", "on", "at", "and", "or", "with", "for", "to", "from",
    "my", "our", "some", "is", "are", "photo", "photos", "picture", "pictures", "image", "images",
}
