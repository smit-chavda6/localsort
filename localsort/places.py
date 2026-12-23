"""Where and when a photo was taken, worked out entirely on this computer.

- The position comes from the photo itself (cameras and phones store it).
- Its name ("Lyon, France") comes from a list of towns that is part of LocalSort
  (data/places.npz). Nothing is looked up online, so nobody learns where you were.
- Positions are kept only in the library's own index, and erased from it when a
  photo is locked.
"""

from __future__ import annotations

import math
import re
import unicodedata
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

DATA = Path(__file__).parent / "data"
EARTH_KM = 6371.0
NO_TOWN_KM = 80      # further than this from any town: name only the country
AT_SEA_KM = 300      # and beyond this, no country either


# --- position ---------------------------------------------------------------
def _degrees(parts, ref, positive: str, negative: str, limit: float) -> float | None:
    if isinstance(ref, bytes):
        ref = ref.decode("ascii", "ignore")
    ref = str(ref or "").strip("\x00 ").upper()[:1]
    if ref not in (positive, negative):
        return None
    d, m, s = (float(x) for x in (list(parts) + [0, 0])[:3])
    value = d + m / 60 + s / 3600
    if not math.isfinite(value) or not 0 <= value <= limit:
        return None
    return -value if ref == negative else value


def position(img: Image.Image) -> tuple[float, float] | None:
    """(latitude, longitude) stored in the photo, or None. Phones that had no
    signal write 0,0 (a spot in the Atlantic): that counts as none."""
    try:
        gps = img.getexif().get_ifd(0x8825)
        lat = _degrees(gps[2], gps.get(1), "N", "S", 90)
        lon = _degrees(gps[4], gps.get(3), "E", "W", 180)
    except Exception:
        return None
    if lat is None or lon is None or (abs(lat) < 1e-4 and abs(lon) < 1e-4):
        return None
    return round(lat, 6), round(lon, 6)


# --- date -------------------------------------------------------------------
# IMG_20240312_101500.jpg, IMG-20240312-WA0004.jpg, Screenshot_2024-05-01-10-22-33.png
_NAME_DATE = re.compile(
    r"(?<!\d)((?:19|20)\d\d)([-_.]?)(0[1-9]|1[0-2])\2(0[1-9]|[12]\d|3[01])"
    r"(?:(?:[-_ T.]|\sat\s)*([01]\d|2[0-3])[-_.:]?([0-5]\d)[-_.:]?([0-5]\d)(?:\d{3})?)?(?!\d)")


def _sensible(when: datetime) -> bool:
    return 1826 <= when.year and when <= datetime.now() + timedelta(days=2)


def date_from_name(name: str) -> datetime | None:
    m = _NAME_DATE.search(name)
    if not m:
        return None
    y, _, mo, d, h, mi, s = m.groups()
    try:
        when = datetime(int(y), int(mo), int(d), int(h or 0), int(mi or 0), int(s or 0))
        return when if when.year >= 1990 and _sensible(when) else None
    except (ValueError, OverflowError, OSError):
        return None


def date_taken(path: Path, img: Image.Image | None = None) -> tuple[datetime, str]:
    """When a photo was taken and how we know: 'photo' (the camera wrote it in),
    'name' (from the file name) or 'file' (only the file's own date: a guess)."""
    try:
        im = img or Image.open(path)
        try:
            exif = im.getexif()
            inside = exif.get_ifd(0x8769)
            for raw in (inside.get(36867), exif.get(36867), inside.get(36868), exif.get(306)):
                try:
                    when = datetime.strptime(str(raw).strip("\x00 ")[:19], "%Y:%m:%d %H:%M:%S")
                    if _sensible(when):
                        return when, "photo"
                except (ValueError, OverflowError, OSError):
                    continue
        finally:
            if img is None:
                im.close()
    except Exception:
        pass
    named = date_from_name(path.name)
    if named:
        return named, "name"
    return datetime.fromtimestamp(path.stat().st_mtime), "file"


# --- names ------------------------------------------------------------------
def _xyz(at: np.ndarray) -> np.ndarray:
    lat, lon = np.radians(at[:, 0].astype(np.float64)), np.radians(at[:, 1].astype(np.float64))
    return np.stack([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)], 1)


# States that changed their name since the list of towns was made, or are only initials there.
_RENAMED = {("IN", "NCT"): "Delhi", ("IN", "Kashmir"): "Jammu and Kashmir", ("IN", "Laccadives"): "Lakshadweep",
            ("IN", "Pondicherry"): "Puducherry"}


class _Towns:
    def __init__(self):
        with np.load(DATA / "places.npz", allow_pickle=False) as z:
            text = lambda key: z[key].tobytes().decode("utf-8").split("\n")
            order = np.argsort(z["at"][:, 0], kind="stable")  # south to north: see _nearest
            self.lat = z["at"][order, 0].astype(np.float64)
            self.at, self.big_at = _xyz(z["at"][order]), _xyz(z["big_at"])
            self.name, self.region, self.country = (
                [values[i] for i in order] for values in (text("name"), text("region"), text("country")))
            self.big_name = text("big_name")
            self.big_country, people = text("big_country"), z["big_people"]
            self.countries = dict(zip(text("codes"), text("countries")))
            self.region = [_RENAMED.get((c, r), r) for c, r in zip(self.country, self.region)]
        self.people = np.asarray(people)
        # A photo in a suburb is easier to find under its city.
        self.reach = np.select([people >= 5_000_000, people >= 1_000_000], [25.0, 15.0], 8.0)


    @lru_cache(maxsize=None)
    def state(self, j: int) -> str:
        """The region of big city j, from the town at its centre. (The list of big
        cities has regions too, but wrong ones: Gujarat's cities under Dadra and
        Nagar Haveli, London under Westminster.)"""
        lat = float(np.degrees(np.arcsin(self.big_at[j][2])))
        i, _ = _nearest(self, self.big_at[j], lat)
        return self.region[i] if self.country[i] == self.big_country[j] else ""


@lru_cache(maxsize=1)
def _towns() -> _Towns:
    return _Towns()


def _km(cos: np.ndarray) -> np.ndarray:
    return EARTH_KM * np.arccos(np.clip(cos, -1, 1))


def _nearest(t: _Towns, p: np.ndarray, lat: float) -> tuple[int, float]:
    """The nearest town and how far it is. Towns further north or south than
    NO_TOWN_KM can't be within it, so usually only a narrow band is searched."""
    band = 1.05 * NO_TOWN_KM / 111.0
    a, b = np.searchsorted(t.lat, (lat - band, lat + band))
    if a < b:
        i = a + int((t.at[a:b] @ p).argmax())
        away = float(_km(t.at[i] @ p))
        if away <= NO_TOWN_KM:
            return i, away
    i = int((t.at @ p).argmax())
    return i, float(_km(t.at[i] @ p))


@lru_cache(maxsize=50_000)
def _name(lat: float, lon: float) -> tuple[str, str, str]:
    t = _towns()
    p = _xyz(np.array([[lat, lon]]))[0]
    i, away = _nearest(t, p, lat)
    if away > AT_SEA_KM:
        return "", "", ""
    country = t.countries.get(t.country[i], t.country[i])
    if away > NO_TOWN_KM:
        return "", "", country
    near = _km(t.big_at @ p) / t.reach
    j = int(near.argmin())
    if near[j] <= 1 and t.big_country[j] == t.country[i]:
        return t.big_name[j], t.state(j) or t.region[i], country
    return t.name[i], t.region[i], country


def find_places(text: str, limit: int = 8) -> list[dict]:
    """Towns, regions and countries whose name starts with (or holds) `text`, the best
    known first: [{town, region, country, lat, lon}]. From the list in LocalSort."""
    from .words import english

    wanted = _plain(english(text)[0])
    parts = [p.strip() for p in wanted.split(",") if p.strip()]
    if not parts or len(parts[0]) < 2:
        return []
    t, first = _towns(), parts[0]
    found: dict[tuple, tuple] = {}

    def add(rank, at):
        lat = float(np.degrees(np.arcsin(np.clip(at[2], -1, 1))))
        lon = float(np.degrees(np.arctan2(at[1], at[0])))
        n = name_of(lat, lon)
        key = (n["town"], n["region"], n["country"])
        # (A suburb is shown as its city, which isn't what you typed.)
        if n["town"] and (rank[0] == 1 or first in _plain(n["town"])) and all(any(p in _plain(k) for k in key[1:]) for p in parts[1:]):
            if key not in found or rank < found[key][0]:
                found[key] = (rank, {**n, "lat": round(lat, 5), "lon": round(lon, 5)})

    big, small = _plain_names()
    for j, name in enumerate(big):
        if first in name:
            add((0 if name == first else 3 if name.startswith(first) else 5, -int(t.people[j])), t.big_at[j])
    tried = 0
    for i, name in enumerate(small):
        if name == first or (len(first) >= 3 and tried < 400 and name.startswith(first)):
            tried += name != first
            add((2 if name == first else 4, len(name)), t.at[i])
    # A region or a country: its biggest town stands for it.
    for j in np.argsort(-t.people):
        if first in (_plain(t.state(int(j))), _plain(t.countries.get(t.big_country[j], ""))):
            add((1, -int(t.people[j])), t.big_at[j])
            if sum(r[0][0] == 1 for r in found.values()) >= 4:
                break
    if not any(r[0][0] == 1 for r in found.values()):
        # A region without a big town (Goa): the towns nearest its middle.
        inside = [i for i, r in enumerate(t.region) if r.lower() == first]
        if inside:
            middle = t.at[inside].mean(axis=0)
            for i in np.argsort(-(t.at[inside] @ middle))[:3]:
                add((1, int(i)), t.at[inside[int(i)]])
    return [n for _, n in sorted(found.values(), key=lambda x: x[0])[:limit]]


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFD", text.casefold())
    return "".join(c for c in text if not unicodedata.combining(c)).strip()


@lru_cache(maxsize=1)
def _plain_names() -> tuple[list[str], list[str]]:
    t = _towns()
    return [_plain(n) for n in t.big_name], [_plain(n) for n in t.name]


def name_of(lat: float, lon: float) -> dict:
    """{'town', 'region', 'country'}: each '' when there's nothing sensible to say.
    The nearest town, so right next to a border it can be the neighbour's."""
    town, region, country = _name(round(lat, 3), round(lon, 3))
    return {"town": town, "region": region, "country": country}
