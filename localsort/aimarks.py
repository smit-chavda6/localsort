"""What a picture's file itself says about being made with AI.

Many image generators write it into the file: ChatGPT, Gemini, Firefly and others
as Content Credentials or the IPTC "digital source type", Stable Diffusion tools
as the settings used. That's stronger evidence than any guess from the picture.

Limits: the marks are read, not verified (anyone could add one), and most apps
and websites remove them. So a mark means "the file says so", and no mark means
nothing at all."""

import io
import mmap
import re
from pathlib import Path

from PIL import Image

MADE, EDITED = "made", "edited"

# https://cv.iptc.org/newscodes/digitalsourcetype/ , also used by Content Credentials.
_SOURCE = re.compile(rb"digitalsourcetype/(trainedAlgorithmicMedia|compositeWithTrainedAlgorithmicMedia"
                     rb"|compositeSynthetic)")
_SETTINGS = re.compile(r"\bSteps: \d+, .*\b(Sampler|CFG scale|Seed): ", re.S)
_MAKERS = re.compile(r"\b(Midjourney|DALL.?E|Stable Diffusion|NovelAI|InvokeAI|ComfyUI|Adobe Firefly|Ideogram"
                     r"|Leonardo\.Ai|Automatic1111)\b", re.I)


def _texts(img: Image.Image):
    """(where, text) for each written note in the file."""
    for key, value in img.info.items():
        if isinstance(value, str):
            yield key.lower(), value
    exif = img.getexif()
    for tag in (0x010E, 0x010F, 0x0131, 0x013B):  # description, make, software, artist
        value = exif.get(tag)
        if isinstance(value, str):
            yield "exif", value
    comment = exif.get_ifd(0x8769).get(0x9286)  # user comment, with an 8-byte encoding name
    if isinstance(comment, bytes):
        kind, body = comment[:8], comment[8:]
        for code in (("utf-16-be", "utf-16-le") if kind.startswith(b"UNICODE") else ("utf-8",)):
            yield "exif", body.decode(code, "ignore")


def read(source: Path | bytes) -> dict | None:
    """{kind: "made" | "edited", by: what the file names, or ""}, or None if it says nothing."""
    try:
        with Image.open(io.BytesIO(source) if isinstance(source, bytes) else source) as img:
            for key, text in _texts(img):
                if key == "workflow" or (key == "prompt" and '"class_type"' in text):
                    return {"kind": MADE, "by": "ComfyUI"}
                if key in ("invokeai_metadata", "sd-metadata", "dream"):
                    return {"kind": MADE, "by": "InvokeAI"}
                if _SETTINGS.search(text):
                    return {"kind": MADE, "by": ""}  # many tools write these
                if key in ("exif", "software", "source") and len(text) < 400 and (m := _MAKERS.search(text)):
                    return {"kind": MADE, "by": m.group(0)}
    except Exception:
        pass  # odd or broken notes: the search below may still find a mark
    try:
        if isinstance(source, bytes):
            kinds = set(_SOURCE.findall(source))
        else:
            with open(source, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
                kinds = set(_SOURCE.findall(data))
    except (OSError, ValueError):
        return None
    # A real photo retouched with AI can carry both, so the weaker claim wins.
    if kinds - {b"trainedAlgorithmicMedia"}:
        return {"kind": EDITED, "by": ""}
    return {"kind": MADE, "by": ""} if kinds else None
