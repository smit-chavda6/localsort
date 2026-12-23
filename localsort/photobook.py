"""A photo book as a PDF, made on this computer.

Pages fill up in the order of the photos: one, two, three or four on a page, in the
arrangement that crops nothing and leaves the least paper empty. Every photo is drawn
again for the page, so where it was taken and other notes in the file aren't in the
book, except the date and place you choose to print.
"""

from __future__ import annotations

import io
import unicodedata
import zlib
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

MM = 72 / 25.4
PAGES = {"a4": (297, 210), "letter": (279.4, 215.9), "square": (210, 210)}  # mm, wide
DPI = 300
FONTS = Path(__file__).parent / "web" / "fonts"
INK, DIM = (28, 28, 30), (105, 105, 110)
MARGIN, GAP, CAPTION = 14.0, 4.0, 9.0  # mm


@dataclass
class Page:
    boxes: list[tuple[int, float, float, float, float]] = field(default_factory=list)  # photo no., x, y, w, h
    captions: list[str] = field(default_factory=list)


# --- arranging ------------------------------------------------------------------
def _fit(ratios: list[float], W: float, H: float) -> tuple[float, list[tuple[float, float, float, float]]]:
    """The fullest arrangement of 1 to 4 photos in W x H: rows or columns that all end
    at the same edge. (share of the paper covered, boxes)"""
    n = len(ratios)
    splits = {1: [[1]], 2: [[2], [1, 1]], 3: [[3], [1, 2], [2, 1], [1, 1, 1]], 4: [[2, 2], [1, 3], [3, 1], [4]]}[n]
    best: tuple[float, list] = (0.0, [])
    for across in (True, False):
        # Columns are rows of the same page turned on its side.
        rs = ratios if across else [1 / r for r in ratios]
        w, h = (W, H) if across else (H, W)
        for split in splits:
            rows, at = [], 0
            for k in split:
                rows.append(rs[at:at + k])
                at += k
            heights = [(w - GAP * (len(r) - 1)) / sum(r) for r in rows]
            room = h - GAP * (len(rows) - 1)
            if min(heights) <= 0:
                continue
            scale = min(1.0, room / sum(heights))
            boxes, y = [], (room - sum(heights) * scale) / 2
            for r, height in zip(rows, heights):
                height *= scale
                x = (w - sum(r) * height - GAP * (len(r) - 1)) / 2
                for ratio in r:
                    boxes.append((x, y, ratio * height, height) if across else (y, x, height, ratio * height))
                    x += ratio * height + GAP
                y += height + GAP
            areas = [b[2] * b[3] for b in boxes]
            # A slightly emptier page is nicer than one big photo beside three tiny ones.
            filled = sum(areas) / (W * H) * (min(areas) / max(areas)) ** 0.2
            if filled > best[0]:
                best = filled, boxes
    return best


def arrange(ratios: list[float], captions: list[str], size: str, most: int) -> list[Page]:
    """Photos in order onto pages, at most `most` on each. Photos with different captions
    (another day or place) don't share a page unless they'd be alone on many."""
    pw, ph = PAGES[size]
    W, H = pw - 2 * MARGIN, ph - 2 * MARGIN - (CAPTION if any(captions) else 0)
    n = len(ratios)
    # The best way to cut the whole row of photos into pages.
    cost = [0.0] + [float("inf")] * n
    cut = [0] * (n + 1)
    fits: dict[tuple[int, int], list] = {}
    for end in range(1, n + 1):
        for k in range(1, min(most, end) + 1):
            start = end - k
            filled, boxes = _fit(ratios[start:end], W, H)
            fits[start, end] = boxes
            changes = sum(captions[i] != captions[i + 1] for i in range(start, end - 1))
            c = cost[start] + (1 - filled) ** 2 + 0.25 + 0.5 * changes + 0.05 * abs(k - (most + 1) / 2)
            if c < cost[end]:
                cost[end], cut[end] = c, start
    pages, end = [], n
    while end:
        start = cut[end]
        said = list(dict.fromkeys(c for c in captions[start:end] if c))
        pages.append(Page([(start + i, MARGIN + x, MARGIN + y, w, h) for i, (x, y, w, h) in enumerate(fits[start, end])],
                          said[:3]))
        end = start
    return pages[::-1]


# --- letters ----------------------------------------------------------------------
# LocalSort's own letters, then what the computer has, for names in other scripts.
_OWN = {False: ("familjen-latin.woff2", "familjen-latin-ext.woff2", "mukta-400.woff2", "mukta-vaani-400.woff2"),
        True: ("familjen-latin.woff2", "familjen-latin-ext.woff2", "mukta-700.woff2", "mukta-vaani-700.woff2")}
_COMPUTERS = ("segoeui.ttf", "Nirmala.ttc", "Nirmala.ttf", "msyh.ttc", "YuGothR.ttc", "malgun.ttf", "DejaVuSans.ttf",
              "NotoSans-Regular.ttf", "NotoSansCJK-Regular.ttc")


@lru_cache(maxsize=None)
def _fonts(px: int, bold: bool) -> list:
    out = []
    for name in _OWN[bold]:
        font = ImageFont.truetype(str(FONTS / name), px)
        if name.startswith("familjen"):
            try:
                font.set_variation_by_axes([700 if bold else 400])
            except (OSError, ValueError):
                pass  # built without variable fonts: the ordinary weight
        out.append(font)
    for name in _COMPUTERS:
        try:
            out.append(ImageFont.truetype(name, px))
        except OSError:
            pass
    return out


@lru_cache(maxsize=4096)
def _has(font, char: str) -> bool:
    def drawn(c):
        m = font.getmask(c)
        return m.size, bytes(m)

    return drawn(char) != drawn("\U0010fffe")


def _runs(text: str, px: int, bold: bool) -> list[tuple]:
    """[(font, piece)]: each letter with a font that has it. Signs that belong to a
    letter, spaces and commas stay with it."""
    out: list[list] = []
    fonts = _fonts(px, bold)
    for c in text:
        joins = c in " ,.-\u200c\u200d" or unicodedata.category(c)[0] == "M"
        if out and joins and (c in "\u200c\u200d" or _has(out[-1][0], c)):
            out[-1][1] += c
            continue
        if joins and c not in " ,.-":
            continue  # a sign whose letter couldn't be drawn
        font = next((f for f in fonts if _has(f, c)), None)
        if font is None:
            if c != " ":
                continue  # no font has it: better nothing than an empty box
            font = fonts[0]
        if out and out[-1][0] is font:
            out[-1][1] += c
        else:
            out.append([font, c])
    return [(f, x) for f, x in out]


def _letters(text: str, mm: float, width: float, bold: bool, colour) -> Image.Image:
    """Words as a sharp picture at 600 dpi, wrapped to `width` mm. The PDF then needs no
    fonts. (Where Pillow lacks FriBiDi, as on Windows, letters that join don't: the app's
    window draws those texts itself and passes them to write.)"""
    dots = 600 / 25.4
    px = max(8, round(mm * dots))
    long = lambda x: sum(f.getlength(piece) for f, piece in _runs(x, px, bold))  # noqa: E731
    lines, line = [], ""
    for word in text.split():
        longer = f"{line} {word}".strip()
        if line and long(longer) > width * dots:
            lines.append(line)
            line = word
        else:
            line = longer
    lines.append(line)
    step = round(px * 1.25)
    wide = min(round(width * dots), round(max(map(long, lines))) + 6)
    im = Image.new("RGB", (max(1, wide), step * len(lines) + round(px * 0.35)), "white")
    d = ImageDraw.Draw(im)
    for i, x in enumerate(lines):
        at = 0.0
        for font, piece in _runs(x, px, bold):
            d.text((at, i * step + px), piece, font=font, fill=colour, anchor="ls")
            at += font.getlength(piece)
    return im


# --- the file ------------------------------------------------------------------------
class _Pdf:
    def __init__(self, out):
        self.out, self.at, self.places = out, 0, {}
        self.count = 2  # 1: catalogue, 2: list of pages
        self.pages: list[int] = []
        self._write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")

    def _write(self, data: bytes) -> None:
        self.out.write(data)
        self.at += len(data)

    def add(self, head: str, stream: bytes | None = None, number: int | None = None) -> int:
        if number is None:
            self.count += 1
            number = self.count
        self.places[number] = self.at
        if stream is None:
            self._write(f"{number} 0 obj\n<<{head}>>\nendobj\n".encode("latin-1"))
        else:
            self._write(f"{number} 0 obj\n<<{head}/Length {len(stream)}>>\nstream\n".encode("latin-1"))
            self._write(stream)
            self._write(b"\nendstream\nendobj\n")
        return number

    def image(self, im: Image.Image, photo: bool) -> int:
        kind = f"/Type/XObject/Subtype/Image/Width {im.width}/Height {im.height}/ColorSpace/DeviceRGB/BitsPerComponent 8"
        if photo:
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=90)
            return self.add(kind + "/Filter/DCTDecode", buf.getvalue())
        return self.add(kind + "/Filter/FlateDecode", zlib.compress(im.tobytes(), 9))

    def page(self, w: float, h: float, pictures: list[tuple[int, float, float, float, float]]) -> None:
        """pictures: (image, x, y, w, h) in mm from the top left corner."""
        draw = "".join(f"q {pw * MM:.3f} 0 0 {ph * MM:.3f} {x * MM:.3f} {(h - y - ph) * MM:.3f} cm /I{n} Do Q\n"
                       for n, x, y, pw, ph in pictures)
        body = self.add("", draw.encode())
        names = "".join(f"/I{n} {n} 0 R" for n, *_ in pictures)
        self.pages.append(self.add(f"/Type/Page/Parent 2 0 R/MediaBox[0 0 {w * MM:.3f} {h * MM:.3f}]"
                                   f"/Resources<</XObject<<{names}>>>>/Contents {body} 0 R"))

    def finish(self, title: str) -> None:
        kids = " ".join(f"{p} 0 R" for p in self.pages)
        self.add(f"/Type/Pages/Count {len(self.pages)}/Kids[{kids}]", number=2)
        self.add("/Type/Catalog/Pages 2 0 R", number=1)
        name = (b"\xfe\xff" + title.encode("utf-16-be")).hex()
        info = self.add(f"/Title<{name}>/Producer(LocalSort)")
        start = self.at
        self._write(f"xref\n0 {self.count + 1}\n0000000000 65535 f \n".encode())
        for n in range(1, self.count + 1):
            self._write(f"{self.places[n]:010d} 00000 n \n".encode())
        self._write(f"trailer\n<</Size {self.count + 1}/Root 1 0 R/Info {info} 0 R>>\nstartxref\n{start}\n%%EOF\n".encode())


def _open(path: Path) -> Image.Image:
    with Image.open(path) as im:
        im.load()
        icc = im.info.get("icc_profile")
        im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
        im = im.convert("RGBA")
        im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im)
    if icc and im.mode in ("RGB", "CMYK", "L"):
        try:  # phones save wide-colour photos; a printer expects plain sRGB
            from PIL import ImageCms

            return ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)),
                                             ImageCms.createProfile("sRGB"), outputMode="RGB")
        except Exception:
            pass
    return im.convert("RGB")


def write(photos: list[dict], out, title: str = "", subtitle: str = "", cover: int | None = None,
          size: str = "a4", most: int = 4, drawn: dict | None = None, progress=lambda done, total: None, should_stop=lambda: False) -> dict:
    """photos: [{path, caption}] in order. Writes the PDF to `out`, a binary file.
    cover: the number of the photo on the front. drawn: {text: its picture at 600 dpi},
    for texts that were drawn elsewhere. Returns {pages, photos, missing}."""
    if size not in PAGES or not 1 <= most <= 4:
        raise ValueError("bad book")
    good, ratios, missing = [], [], 0
    for p in photos:
        try:
            with Image.open(p["path"]) as im:
                w, h = im.size
                if im.getexif().get(0x0112) in (5, 6, 7, 8):
                    w, h = h, w
            # A very long screenshot or panorama keeps its shape; it's just small.
            good.append(p)
            ratios.append(min(8.0, max(0.125, w / h)))
        except Exception:
            missing += 1
    if not good:
        raise ValueError("None of these photos can be opened.")
    W, H = PAGES[size]
    pdf = _Pdf(out)

    def words(text, mm, bold, colour):
        """(image, its width and height in mm)"""
        im = (drawn or {}).get(text) or _letters(text, mm, W - 2 * MARGIN, bold, colour)
        return pdf.image(im.convert("RGB"), False), im.width * 25.4 / 600, im.height * 25.4 / 600

    def placed(path, x, y, w, h):
        im = _open(Path(path))
        im.thumbnail((max(1, round(w / 25.4 * DPI)), max(1, round(h / 25.4 * DPI))), Image.LANCZOS)
        # Inside its box without stretching, for the few shapes that were limited above.
        k = min(w / im.width, h / im.height)
        pw, ph = im.width * k, im.height * k
        return pdf.image(im, True), x + (w - pw) / 2, y + (h - ph) / 2, pw, ph

    if title or subtitle:
        path = photos[cover]["path"] if cover is not None and 0 <= cover < len(photos) else good[0]["path"]
        pictures, below = [], H - MARGIN
        for text, mm, bold, colour in ((subtitle, 4.6, False, DIM), (title, 13, True, INK)):
            if text:
                n, w, h = words(text, mm, bold, colour)
                below -= h
                pictures.append((n, MARGIN, below, w, h))
        try:
            im = _open(Path(path))
        except Exception:
            im = _open(Path(good[0]["path"]))
        room = (W, max(30.0, below - 7))  # the front photo runs to the edges
        im = ImageOps.fit(im, (round(room[0] / 25.4 * DPI), round(room[1] / 25.4 * DPI)), Image.LANCZOS, centering=(0.5, 0.4))
        pictures.append((pdf.image(im, True), 0, 0, *room))
        pdf.page(W, H, pictures)
    pages = arrange(ratios, [p.get("caption") or "" for p in good], size, most)
    done = 0
    for page in pages:
        if should_stop():
            raise InterruptedError
        pictures = []
        for i, x, y, w, h in page.boxes:
            try:
                pictures.append(placed(good[i]["path"], x, y, w, h))
            except Exception:
                missing += 1
            done += 1
            progress(done, len(good))
        x = MARGIN
        for text in page.captions:
            n, w, h = words(text, 3.4, False, DIM)
            if x > MARGIN and x + w > W - MARGIN:
                break
            pictures.append((n, x, H - MARGIN - h + 2.5, w, h))
            x += w + 8
        pdf.page(W, H, pictures)
    pdf.finish(title or "Photos")
    return {"pages": len(pdf.pages), "photos": len(good), "missing": missing}
