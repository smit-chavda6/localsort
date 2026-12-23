"""Trips and events: photos grouped by when and where they were taken.

Worked out from the photos' own dates and places, on this computer:
- Home is wherever you take photos on many different days (more than one is fine).
- A trip is a run of photos taken away from home. It ends when you're back, or
  after three days without a photo. Camera photos without a place, taken during
  a trip, belong to it.
- An event is a day, or a few in a row, with far more photos than you usually take.

What you decide always wins. Renaming, joining or changing a group pins its
photos to it; new photos that would have been in it still join it.
"""

from __future__ import annotations

import re
import time
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from .organizer import LIVE, REVIEW_FOLDER
from .places import name_of

HOME_KM = 50.0  # this close to home is home
HOME_DAYS = 10  # different days with photos there...
HOME_SPAN = 60  # ...over at least this many days
TRIP_GAP = timedelta(days=3)
NO_HOME_GAP = timedelta(hours=36)  # when we don't know where home is
FEWEST = 5  # photos in a trip
EVENT = 12  # photos in a day, at least, to be an event
BUSY = 3.0  # and this many times your usual day
LONGEST_EVENT = 4  # days
_NIGHT = timedelta(hours=4)  # a party that ends at 2 is still last night's
_RECEIVED = re.compile(r"-WA\d+", re.IGNORECASE)  # sent to you, so not taken by you

SCHEMA = """
CREATE TABLE IF NOT EXISTS trips (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, hidden INTEGER DEFAULT 0, created REAL);
-- trip_id 0: you took this photo out, so it's in no trip.
CREATE TABLE IF NOT EXISTS trip_photos (image_id INTEGER PRIMARY KEY, trip_id INTEGER);
"""


def _km(lat1, lon1, lat2, lon2):
    a1, o1, a2, o2 = (np.radians(v) for v in (lat1, lon1, lat2, lon2))
    h = np.sin((a2 - a1) / 2) ** 2 + np.cos(a1) * np.cos(a2) * np.sin((o2 - o1) / 2) ** 2
    return 12742.0 * np.arcsin(np.sqrt(np.clip(h, 0, 1)))


def _photos(index) -> list[dict]:
    """Photos with a trustworthy moment, oldest first. Documents and screenshots
    aren't memories of a trip."""
    from .ocr import OCR_CATEGORIES
    from .organizer import is_sensitive

    out = []
    for image_id, taken, cat, lat, lon, dated, dest in index.db.execute(
            f"SELECT id, taken, category, lat, lon, dated, dest FROM images WHERE {LIVE}"
            " AND dated IN ('photo', 'name') AND taken IS NOT NULL ORDER BY taken, id"):
        main = cat.split("/", 1)[0]
        if is_sensitive(main) or main in OCR_CATEGORIES:
            continue
        try:
            at = datetime.fromisoformat(taken).replace(tzinfo=None)
        except ValueError:
            continue
        if dated == "name" and (_RECEIVED.search(Path(dest).name) or (at.hour, at.minute, at.second) == (0, 0, 0)):
            continue
        out.append({"id": image_id, "at": at, "category": cat, "lat": lat, "lon": lon})
    return out


def homes(photos: list[dict]) -> list[tuple[float, float]]:
    """Places with photos on many different days."""
    cells: dict[tuple[float, float], set] = {}
    for p in photos:
        if p["lat"] is not None:
            cells.setdefault((round(p["lat"], 1), round(p["lon"], 1)), set()).add(p["at"].date())
    all_days = set().union(*cells.values()) if cells else set()
    found = []
    while cells:
        keys = list(cells)
        at = np.array(keys)
        best = None
        # The busiest cells are enough: home is among them.
        for k in sorted(keys, key=lambda k: -len(cells[k]))[:200]:
            near = _km(k[0], k[1], at[:, 0], at[:, 1]) <= HOME_KM / 2
            days = set().union(*(cells[keys[i]] for i in np.nonzero(near)[0]))
            if best is None or len(days) > len(best[1]):
                best = (k, days, near)
        k, days, near = best
        if len(days) < max(HOME_DAYS, 0.15 * len(all_days)) or (max(days) - min(days)).days < HOME_SPAN:
            break
        found.append(k)
        for i in np.nonzero(near)[0]:
            del cells[keys[i]]
    return found


def _automatic(photos: list[dict]) -> list[dict]:
    """[{kind, photos}] from dates and places alone."""
    base = homes(photos)
    groups, run = [], []

    def close():
        nonlocal run
        if len(run) >= FEWEST:
            groups.append(run)
        run = []

    for p in photos:
        if p["lat"] is None:
            continue
        away = not base or min(float(_km(p["lat"], p["lon"], *h)) for h in base) > HOME_KM
        if not away:
            close()
            continue
        if run and p["at"] - run[-1]["at"] > (TRIP_GAP if base else NO_HOME_GAP):
            close()
        run.append(p)
    close()

    used: set[int] = set()
    out = []
    for run in groups:
        first, last = run[0]["at"], run[-1]["at"]
        inside = {p["id"] for p in run}
        got = [p for p in photos if p["id"] in inside or (p["lat"] is None and first <= p["at"] <= last)]
        got = [p for p in got if p["id"] not in used]
        used |= {p["id"] for p in got}
        out.append({"kind": "trip", "photos": got})

    days: dict = {}
    for p in photos:
        if p["id"] not in used:
            days.setdefault((p["at"] - _NIGHT).date(), []).append(p)
    if days:
        usual = float(np.median([len(v) for v in days.values()])) if len(days) >= 8 else 1.0
        bar = max(EVENT, BUSY * usual)
        run = []
        for day in [*sorted(days), None]:
            busy = day is not None and len(days[day]) >= bar
            if run and (not busy or day - run[-1] > timedelta(days=1) or len(run) >= LONGEST_EVENT):
                out.append({"kind": "event", "photos": [p for d in run for p in days[d]]})
                run = []
            if busy:
                run.append(day)
    return out


def _places(photos: list[dict]) -> list[dict]:
    """Where it was, in up to two names: a town if most photos are from one, else
    the region or country they share."""
    named = [name_of(p["lat"], p["lon"]) for p in photos if p["lat"] is not None]
    named = [n for n in named if n["country"]]
    if not named:
        return []

    def share(keys):
        count: dict[tuple, int] = {}
        for n in named:
            if n[keys[0]]:
                k = tuple(n[x] for x in keys)
                count[k] = count.get(k, 0) + 1
        return sorted(((v / len(named), k) for k, v in count.items()), reverse=True)

    towns, regions = share(("town", "region", "country")), share(("region", "country"))
    place = lambda k: dict(zip(("town", "region", "country"), k))  # noqa: E731
    if towns and towns[0][0] >= 0.6:
        return [place(towns[0][1])]
    if regions and regions[0][0] >= 0.6:
        return [place(("", *regions[0][1]))]
    big = [k for s, k in towns if s >= 0.2][:2]
    if big:
        return [place(k) for k in big]
    countries = share(("country",))
    return [place(("", "", k[0])) for _, k in countries[:2]]


def _subject(photos: list[dict]) -> str:
    """The folder most of an event's photos are in ("Events/Birthdays")."""
    count: dict[str, int] = {}
    for p in photos:
        if p["category"] != REVIEW_FOLDER:
            count[p["category"]] = count.get(p["category"], 0) + 1
    if not count:
        return ""
    best = max(count, key=lambda k: (count[k], k))
    return best if count[best] >= 0.5 * len(photos) else ""


def all_groups(index) -> list[dict]:
    """Every trip and event, newest first, hidden ones too."""
    photos = _photos(index)
    by_id = {p["id"]: p for p in photos}
    kept = {i: (name, bool(hidden)) for i, name, hidden in index.db.execute("SELECT id, name, hidden FROM trips")}
    pinned = dict(index.db.execute("SELECT image_id, trip_id FROM trip_photos"))
    members: dict[int, list[dict]] = {i: [] for i in kept}
    for image_id, trip in pinned.items():
        if trip in members and image_id in by_id:
            members[trip].append(by_id[image_id])
    kinds, out = {}, []
    for g in _automatic(photos):
        count: dict[int, int] = {}
        for p in g["photos"]:
            t = pinned.get(p["id"], 0)
            if t in kept:
                count[t] = count.get(t, 0) + 1
        free = [p for p in g["photos"] if p["id"] not in pinned]
        if count:  # new photos join the group you made of the others
            mine = max(count, key=lambda t: (count[t], -t))
            members[mine] += free
            kinds.setdefault(mine, g["kind"])
        elif len(free) >= FEWEST:
            out.append({"id": f"p{min(p['id'] for p in free)}", "name": None, "hidden": False,
                        "kind": g["kind"], "photos": free})
    for t, (name, hidden) in kept.items():
        if members[t]:
            out.append({"id": f"t{t}", "name": name, "hidden": hidden,
                        "kind": kinds.get(t, "trip"), "photos": members[t]})
    for g in out:
        g["photos"].sort(key=lambda p: (p["at"], p["id"]))
        g["ids"] = [p["id"] for p in g["photos"]]
        g["start"], g["end"] = g["photos"][0]["at"].isoformat(), g["photos"][-1]["at"].isoformat()
        g["places"] = _places(g["photos"])
        g["subject"] = _subject(g["photos"]) if g["kind"] == "event" else ""
        del g["photos"]
    out.sort(key=lambda g: g["start"], reverse=True)
    return out


# --- your changes --------------------------------------------------------------------
def snapshot(index) -> tuple[list, list]:
    """Everything you decided, for Undo. It's small: only groups you changed."""
    return (index.db.execute("SELECT id, name, hidden, created FROM trips").fetchall(),
            index.db.execute("SELECT image_id, trip_id FROM trip_photos").fetchall())


def put_back(index, before: tuple[list, list]) -> None:
    index.db.execute("DELETE FROM trips")
    index.db.execute("DELETE FROM trip_photos")
    index.db.executemany("INSERT INTO trips VALUES (?,?,?,?)", before[0])
    index.db.executemany("INSERT INTO trip_photos VALUES (?,?)", before[1])
    index.commit()


def _pin(index, group: dict, ids: list[int] | None = None) -> int:
    """Keep a group as it is from now on. Returns its number."""
    if group["id"].startswith("t"):
        trip = int(group["id"][1:])
    else:
        trip = index.db.execute("INSERT INTO trips(name, created) VALUES (NULL, ?)", (time.time(),)).lastrowid
    index.db.executemany("INSERT OR REPLACE INTO trip_photos VALUES (?,?)",
                         [(i, trip) for i in (group["ids"] if ids is None else ids)])
    return trip


def change(index, what: str, group_ids: list[str], name: str | None = None,
           photos: list[int] = ()) -> str:
    """rename | join | hide | show | take-out. Returns the group's id afterwards."""
    known = {g["id"]: g for g in all_groups(index)}
    groups = [known[i] for i in dict.fromkeys(group_ids)]  # KeyError: it's gone
    if not groups:
        raise ValueError("Choose a trip first.")
    if what == "rename":
        name = " ".join((name or "").split())[:80] or None
        trip = _pin(index, groups[0])
        index.db.execute("UPDATE trips SET name=? WHERE id=?", (name, trip))
    elif what == "join":
        if len(groups) < 2:
            raise ValueError("Choose at least two to join.")
        # Your own name survives; otherwise the biggest one leads.
        lead = max(groups, key=lambda g: (g["name"] is not None, len(g["ids"])))
        trip = _pin(index, lead, [i for g in groups for i in g["ids"]])
        for g in groups:
            if g is not lead and g["id"].startswith("t"):
                old = int(g["id"][1:])
                index.db.execute("UPDATE trip_photos SET trip_id=? WHERE trip_id=?", (trip, old))
                index.db.execute("DELETE FROM trips WHERE id=?", (old,))
    elif what in ("hide", "show"):
        for g in groups:
            trip = _pin(index, g)
            index.db.execute("UPDATE trips SET hidden=? WHERE id=?", (int(what == "hide"), trip))
    elif what == "take-out":
        out = set(photos) & set(groups[0]["ids"])
        trip = _pin(index, groups[0])
        index.db.executemany("UPDATE trip_photos SET trip_id=0 WHERE image_id=?", [(i,) for i in out])
        if len(out) == len(groups[0]["ids"]):
            index.db.execute("DELETE FROM trips WHERE id=?", (trip,))
    else:
        raise ValueError("unknown action")
    index.commit()
    return f"t{trip}"
