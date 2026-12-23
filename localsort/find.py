"""Search filters: who, where, when, which folder, and your favourites.

They can be chosen on the screen or simply typed: "Mum, beach, 2024" is read as
the person Mum, the year 2024 and the word "beach". Only names this library
knows are read as filters; every other word is searched for as before.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .organizer import LIVE
from .places import name_of

_YEAR = re.compile(r"(?:19|20)\d\d")
_JOINING = {"in", "at", "with", "from", "of", "and", "near", "on", "to", "during", "the", "my"}
_FAVOURITE = {"favourite", "favourites", "favorite", "favorites"}


@dataclass
class Filters:
    people: list[int] = field(default_factory=list)  # photos with all of them
    place: str = ""  # "town|region|country"; an empty part means all of the rest
    year: int | None = None
    folder: str = ""
    favourite: bool = False
    trip: str = ""

    def __bool__(self) -> bool:
        return bool(self.people or self.place or self.year or self.folder or self.favourite or self.trip)

    @classmethod
    def from_query(cls, query: dict) -> "Filters":
        """From the parts of a web address: {name: [values]}."""
        one = lambda k: (query.get(k) or [""])[0][:300]  # noqa: E731
        year = one("year")
        return cls([int(p) for p in query.get("person") or [] if p.isdigit()][:10], one("place"),
                   int(year) if year.isdigit() else None, one("folder"), one("fav") == "1", one("trip"))

    def public(self) -> dict:
        return {"people": self.people, "place": self.place, "year": self.year,
                "folder": self.folder, "favourite": self.favourite}


def _located(index) -> list[tuple[int, dict]]:
    return [(i, name_of(lat, lon)) for i, lat, lon in index.db.execute(
        f"SELECT id, lat, lon FROM images WHERE {LIVE} AND lat IS NOT NULL AND lon IS NOT NULL")]


def _in_place(place: str, n: dict) -> bool:
    town, region, country = (place.split("|") + ["", ""])[:3]
    return ((not town or n["town"] == town) and (not region or n["region"] == region)
            and (not country or n["country"] == country))


def options(index) -> dict:
    """What there is to choose from, with how many photos each has."""
    from .faces import list_people

    towns: dict[tuple, int] = {}
    for _, n in _located(index):
        if n["country"]:
            key = (n["country"], n["region"], n["town"])
            towns[key] = towns.get(key, 0) + 1
    places = []
    for country in sorted({k[0] for k in towns}):
        mine = {k: v for k, v in towns.items() if k[0] == country}
        places.append({"key": f"||{country}", "country": country, "region": "", "town": "", "photos": sum(mine.values())})
        for region in sorted({k[1] for k in mine if k[1]}):
            here = {k: v for k, v in mine.items() if k[1] == region}
            if region not in {k[2] for k in here}:
                places.append({"key": f"|{region}|{country}", "country": country, "region": region, "town": "",
                               "photos": sum(here.values())})
        for (_, region, town), n in sorted(mine.items(), key=lambda kv: kv[0][2]):
            if town:
                places.append({"key": f"{town}|{region}|{country}", "country": country, "region": region,
                               "town": town, "photos": n})
    years = index.db.execute(
        f"SELECT CAST(substr(taken, 1, 4) AS INTEGER) y, COUNT(*) FROM images WHERE {LIVE}"
        " AND taken IS NOT NULL GROUP BY y ORDER BY y DESC").fetchall()
    fav = index.db.execute(f"SELECT COUNT(*) FROM images WHERE {LIVE} AND favourite=1").fetchone()[0]
    return {"people": [{"id": p["id"], "name": p["name"], "photos": p["photos"], "cover_face": p["cover_face"]}
                       for p in list_people(index) if p["name"]],
            "places": places, "years": [{"year": y, "photos": n} for y, n in years if y], "favourites": fav}


def _words(text: str) -> list[str]:
    from .ocr import normalize

    return [w for w in (normalize(x) for x in re.split(r"[\s,;]+", text)) if w]


def read(index, query: str) -> tuple[Filters, str]:
    """(filters found in the words, the words left over)."""
    opts = options(index)
    raw = [w for w in re.split(r"[\s,;]+", query) if w]
    norm = ["".join(_words(w)) for w in raw]
    gone = [False] * len(raw)
    f = Filters()

    def take(words: list[str]) -> bool:
        """Find these words side by side, and mark them as read."""
        n = len(words)
        for i in range(len(norm) - n + 1):
            if n and norm[i:i + n] == words and not any(gone[i:i + n]):
                gone[i:i + n] = [True] * n
                return True
        return False

    people = sorted(opts["people"], key=lambda p: -len(p["name"]))
    first: dict[str, int] = {}
    for p in people:
        w = _words(p["name"])
        first[w[0] if w else ""] = first.get(w[0] if w else "", 0) + 1
    for p in people:
        if take(_words(p["name"])):
            f.people.append(p["id"])
    for p in people:  # a first name is enough when only one person has it
        w = _words(p["name"])
        if p["id"] not in f.people and len(w) > 1 and first[w[0]] == 1 and take(w[:1]):
            f.people.append(p["id"])
    # "Goa" the region before a town of the same name: the wider place has more photos.
    named = [((p["town"] or p["region"] or p["country"]), p) for p in opts["places"]]
    for name, p in sorted(named, key=lambda x: (-len(x[0]), -x[1]["photos"])):
        if len(name) >= 3 and take(_words(name)):
            f.place = p["key"]
            break
    years = {y["year"] for y in opts["years"]}
    for i, w in enumerate(norm):
        if not gone[i] and _YEAR.fullmatch(w) and int(w) in years:
            f.year, gone[i] = int(w), True
            break
    if opts["favourites"]:
        for i, w in enumerate(norm):
            if not gone[i] and w in _FAVOURITE:
                f.favourite, gone[i] = True, True
    if not f:
        return f, query
    left = [(w, n) for w, n, g in zip(raw, norm, gone) if not g]
    while left and left[0][1] in _JOINING:
        left.pop(0)
    while left and left[-1][1] in _JOINING:
        left.pop()
    return f, " ".join(w for w, _ in left)


def matching(index, f: Filters) -> list[int]:
    """Photos that pass every filter, newest first."""
    from .faces import person_photos

    rows = index.list_images(category=f.folder or None, also=True)
    if f.favourite:
        rows = [r for r in rows if r["favourite"]]
    if f.year:
        rows = [r for r in rows if (r["taken"] or "").startswith(f"{f.year:04d}")]
    ids = {r["id"] for r in rows}
    for person in f.people:
        ids &= {i for i, _ in person_photos(index, person)}
    if f.place:
        ids &= {i for i, n in _located(index) if _in_place(f.place, n)}
    if f.trip:
        from .trips import all_groups

        ids &= {i for g in all_groups(index) if g["id"] == f.trip for i in g["ids"]}
    rows = sorted((r for r in rows if r["id"] in ids), key=lambda r: (r["taken"] or "", r["id"]), reverse=True)
    return [r["id"] for r in rows]
