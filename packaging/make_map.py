"""Build the offline world map and place names (localsort/data/world.json.gz, places.npz).

Only needed to refresh the map; the results are committed. Needs shapely, the
Natural Earth GeoJSON files (public domain) in one folder, and GeoNames' towns as
rg_cities1000.csv (CC BY 4.0; from the reverse_geocoder package):
    python packaging/make_map.py <natural earth folder> <rg_cities1000.csv>
"""
import csv
import gzip
import json
import sys
from pathlib import Path

import numpy as np
from shapely import box, make_valid
from shapely.geometry import shape
from shapely.strtree import STRtree

SRC, TOWNS = Path(sys.argv[1]), Path(sys.argv[2])
OUT = Path(__file__).resolve().parent.parent / "localsort" / "data"
TILE = 10  # degrees: the detailed map is cut into squares, so only what's visible is drawn


def load(name):
    return json.loads((SRC / f"ne_{name}.geojson").read_text(encoding="utf-8"))["features"]


def rings(geom):
    if geom.is_empty:
        return
    if geom.geom_type == "Polygon":
        yield geom.exterior.coords
        for r in geom.interiors:
            yield r.coords
    elif geom.geom_type in ("LineString", "LinearRing"):
        yield geom.coords
    elif hasattr(geom, "geoms"):
        for g in geom.geoms:
            yield from rings(g)


def pack(coords, unit):
    """Whole-number steps from point to point: compresses very well."""
    a = np.round(np.asarray(coords)[:, :2] * unit).astype(int)
    a = a[np.r_[True, (np.diff(a, axis=0) != 0).any(axis=1)]]
    return np.vstack([a[:1], np.diff(a, axis=0)]).ravel().tolist() if len(a) > 1 else None


def packed(geom, unit):
    return [p for p in (pack(r, unit) for r in rings(geom)) if p]


def areas(name, tol):
    return [make_valid(shape(f["geometry"]).simplify(tol)) for f in load(name)]


def lines(name, tol):
    return [shape(f["geometry"]).simplify(tol) for f in load(name)]


def tiles(geoms, unit):
    out = {}
    parts = [p for g in geoms for p in (g.geoms if hasattr(g, "geoms") else [g])]
    tree = STRtree(parts)
    for x in range(-180, 180, TILE):
        for y in range(-90, 90, TILE):
            b = box(x - .02, y - .02, x + TILE + .02, y + TILE + .02)  # overlap hides the seams
            got = [parts[i].intersection(b) for i in tree.query(b)]
            p = [r for g in got if not g.is_empty for r in packed(g, unit)]
            if p:
                out[f"{x},{y}"] = p
    return out


low_land = [g for g in areas("50m_land", .05) if g.area > .02]
world = {
    "low": {"unit": 100,
            "land": [r for g in low_land for r in packed(g, 100)],
            "lakes": [r for g in areas("50m_lakes", .05) if g.area > .3 for r in packed(g, 100)],
            "borders": [r for g in lines("50m_admin_0_boundary_lines_land", .05) for r in packed(g, 100)]},
    "high": {"unit": 1000, "tile": TILE,
             "land": tiles(areas("10m_land", .004), 1000),
             "lakes": tiles([g for g in areas("10m_lakes", .004) if g.area > .004], 1000),
             "borders": tiles(lines("10m_admin_0_boundary_lines_land", .004), 1000)},
}
countries, names = [], {}
for f in load("10m_admin_0_countries"):
    p = f["properties"]
    code = p["ISO_A2_EH"]
    if code and code != "-99" and (code not in names or p["ISO_A2"] == code):
        names[code] = p["NAME_LONG"] if len(p["NAME_LONG"]) < 30 else p["NAME"]
    if p["ISO_A2_EH"] != "-99" and p["TYPE"] != "Dependency":
        countries.append([p["NAME"], round(p["LABEL_X"], 2), round(p["LABEL_Y"], 2), p["LABELRANK"]])
names |= {"BQ": "Caribbean Netherlands", "CC": "Cocos Islands", "CX": "Christmas Island",
          "GF": "French Guiana", "GP": "Guadeloupe", "MQ": "Martinique", "RE": "Réunion",
          "SJ": "Svalbard", "TK": "Tokelau", "YT": "Mayotte"}
world["countries"] = sorted(countries, key=lambda c: c[3])
cities = [f["properties"] for f in load("10m_populated_places_simple")]
world["cities"] = [[c["name"], round(c["longitude"], 3), round(c["latitude"], 3), c["scalerank"]]
                   for c in sorted(cities, key=lambda c: (c["scalerank"], -c["pop_max"]))]
OUT.mkdir(exist_ok=True)
raw = json.dumps(world, ensure_ascii=False, separators=(",", ":")).encode()
(OUT / "world.json.gz").write_bytes(gzip.compress(raw, 9, mtime=0))

rows = list(csv.DictReader(open(TOWNS, encoding="utf-8")))
big = [c for c in cities if c["pop_max"] >= 200_000 and c["iso_a2"] in names]
lines_ = lambda values: np.frombuffer("\n".join(values).encode(), dtype=np.uint8)
np.savez_compressed(
    OUT / "places.npz",
    at=np.array([[float(r["lat"]), float(r["lon"])] for r in rows], dtype=np.float32),
    name=lines_(r["name"] for r in rows), region=lines_(r["admin1"] for r in rows),
    country=lines_(r["cc"] for r in rows),
    big_at=np.array([[c["latitude"], c["longitude"]] for c in big], dtype=np.float32),
    big_people=np.array([c["pop_max"] for c in big], dtype=np.int32),
    big_name=lines_(c["name"] for c in big), big_country=lines_(c["iso_a2"] for c in big),
    big_region=lines_((c["adm1name"] or "") for c in big),
    codes=lines_(names), countries=lines_(names.values()))
for n in ("world.json.gz", "places.npz"):
    print(n, f"{(OUT / n).stat().st_size / 1e6:.2f} MB")
print("unpacked", f"{len(raw) / 1e6:.1f} MB;", len(world["high"]["land"]), "tiles;", len(rows), "towns;",
      len(big), "big cities")
