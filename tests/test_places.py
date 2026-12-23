"""Dates, places, the map and the timeline: read and named without going online."""

import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from localsort import places
from localsort.organizer import Index, SortOptions, lock_image, sort_images
from localsort.places import date_from_name, date_taken, name_of, position
from localsort.review_server import ReviewApp

LISBON, SYDNEY = (38.7110, -9.1390), (-33.8600, 151.2100)


class OneFolder:
    def classify(self, images):
        from localsort.model import Prediction

        return [Prediction("Travel/Cities", 0.9, {"Travel/Cities": 0.9}) for _ in images]


def _parts(v):
    d = int(v)
    m = int((v - d) * 60)
    return float(d), float(m), round((v - d - m / 60) * 3600, 4)


def photo(path: Path, at=None, when=None, colour=(10, 90, 200)) -> Path:
    im = Image.new("RGB", (64, 48), colour)
    exif = im.getexif()
    if at:
        gps = exif.get_ifd(0x8825)
        gps[1], gps[2] = "N" if at[0] >= 0 else "S", _parts(abs(at[0]))
        gps[3], gps[4] = "E" if at[1] >= 0 else "W", _parts(abs(at[1]))
    if when:
        exif.get_ifd(0x8769)[36867] = when
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, exif=exif)
    return path


@pytest.mark.parametrize("at", [LISBON, SYDNEY, (64.14, -21.9), (0.5, 0.5)])
def test_position_is_read_from_the_photo(tmp_path, at):
    with Image.open(photo(tmp_path / "a.jpg", at)) as im:
        assert position(im) == pytest.approx(at, abs=1e-5)


def test_no_or_broken_position_counts_as_none(tmp_path):
    with Image.open(photo(tmp_path / "a.jpg")) as im:
        assert position(im) is None
    with Image.open(photo(tmp_path / "b.jpg", (0.0, 0.0))) as im:  # no signal
        assert position(im) is None

    class Odd:
        def __init__(self, gps):
            self.gps = gps

        def getexif(self):
            return self

        def get_ifd(self, _):
            return self.gps

    good = {1: "N", 2: (38, 42, 39.6), 3: "W", 4: (9, 8, 20.4)}
    assert position(Odd(good)) == pytest.approx((38.711, -9.139))
    assert position(Odd({**good, 1: b"S\x00"}))[0] < 0
    for bad in ({}, {**good, 2: (138, 0, 0)}, {**good, 2: (float("nan"), 0, 0)}, {**good, 1: ""},
                {**good, 4: "x"}, {1: "N", 2: (1, 2, 3)}):
        assert position(Odd(bad)) is None


@pytest.mark.parametrize("name, when", [
    ("IMG_20240312_101500.jpg", datetime(2024, 3, 12, 10, 15)),
    ("IMG-20240501-WA0004.jpg", datetime(2024, 5, 1)),
    ("PXL_20230704_183000123.jpg", datetime(2023, 7, 4, 18, 30)),
    ("Screenshot_2024-05-01-10-22-33.png", datetime(2024, 5, 1, 10, 22, 33)),
    ("WhatsApp Image 2023-01-05 at 10.11.12.jpeg", datetime(2023, 1, 5, 10, 11, 12)),
    ("DSC_20130230.jpg", None), ("12345678901234.jpg", None), ("29991231.jpg", None), ("scan 1984.jpg", None),
])
def test_dates_in_file_names(name, when):
    assert date_from_name(name) == when


def test_the_cameras_date_wins_then_the_name_then_the_file(tmp_path):
    p = photo(tmp_path / "IMG_20240312_101500.jpg", when="2021:06:05 07:08:09")
    assert date_taken(p) == (datetime(2021, 6, 5, 7, 8, 9), "photo")
    p = photo(tmp_path / "IMG_20240313_101500.jpg", when="0000:00:00 00:00:00")
    assert date_taken(p) == (datetime(2024, 3, 13, 10, 15), "name")
    p = photo(tmp_path / "holiday.jpg")
    assert date_taken(p) == (datetime.fromtimestamp(p.stat().st_mtime), "file")


def test_names_of_places():
    assert name_of(*LISBON)["town"] == "Lisbon" and name_of(*LISBON)["country"] == "Portugal"
    assert name_of(*SYDNEY)["country"] == "Australia"
    assert name_of(40.689, -74.044)["town"] == "New York"  # a suburb goes with its city
    for lat, lon, town in ((23.03, 72.58, "Ahmedabad"), (21.17, 72.83, "Surat"), (22.3, 73.2, "Vadodara")):
        assert name_of(lat, lon) == {"town": town, "region": "Gujarat", "country": "India"}
    assert name_of(28.61, 77.2)["region"] == "Delhi" and name_of(51.5, -0.12)["region"] == "England"
    assert name_of(30, -40) == {"town": "", "region": "", "country": ""}  # mid-Atlantic
    for lat, lon in ((90, 0), (-90, 0), (0, 180), (-16.8, -179.99)):
        name_of(lat, lon)


def test_quick_lookup_finds_the_really_nearest_town():
    t = places._towns()
    rng = np.random.default_rng(1)
    for lat, lon in zip(rng.uniform(-60, 70, 60), rng.uniform(-180, 180, 60)):
        p = places._xyz(np.array([[lat, lon]]))[0]
        assert places._nearest(t, p, lat)[0] == int((t.at @ p).argmax())


def library(tmp_path, *photos):
    sort_images(tmp_path / "in", tmp_path / "lib", OneFolder(), SortOptions(ocr=False))
    return tmp_path / "lib"


def test_sorting_keeps_place_and_date_for_the_map(tmp_path):
    photo(tmp_path / "in/a.jpg", LISBON, "2023:07:01 10:00:00")
    photo(tmp_path / "in/b.jpg", None, "2022:07:01 10:00:00", (200, 10, 10))
    m = ReviewApp(library(tmp_path), []).moments()
    assert m["waiting"] == 0 and m["mains"] == ["Travel"]
    b, a = m["photos"]  # oldest first
    assert b[1] == "2022-07-01T10:00" and b[5] == -1 and b[6] is None
    assert m["places"][a[5]] == {"town": "Lisbon", "region": "Lisbon", "country": "Portugal"}
    assert a[6:] == pytest.approx(LISBON, abs=1e-4)


def test_older_libraries_are_read_in_the_background(tmp_path):
    import time

    photo(tmp_path / "in/IMG_20200102_030405.jpg", SYDNEY)
    lib = library(tmp_path)
    index = Index(lib)
    index.db.execute("UPDATE images SET dated=NULL, lat=NULL, lon=NULL, taken='2026-01-01T00:00:00'")
    index.commit()
    app = ReviewApp(lib, [])
    assert app.moments()["waiting"] == 1
    for _ in range(100):
        m = app.moments()
        if not m["waiting"]:
            break
        time.sleep(0.05)
    assert m["photos"][0][1] == "2020-01-02T03:04"
    assert m["places"][0]["country"] == "Australia"


def test_private_photos_are_never_covers(tmp_path):
    photo(tmp_path / "in/a.jpg", LISBON)
    lib = library(tmp_path)
    index = Index(lib)
    for cat, private in (("Travel/Cities", 0), ("Documents/ID cards", 1), ("Screenshots/Chats", 1), ("_Review", 1)):
        index.db.execute("UPDATE images SET category=?, sharpness=NULL", (cat,))
        index.commit()
        assert ReviewApp(lib, []).moments()["photos"][0][3] == private, cat


def test_locking_a_photo_erases_where_and_when(tmp_path):
    from localsort.vault import Vault

    photo(tmp_path / "in/a.jpg", LISBON, "2023:07:01 10:00:00")
    lib = library(tmp_path)
    index = Index(lib)
    vault = Vault(lib)
    vault.create("a long enough passphrase")
    lock_image(lib, index, 1, vault)
    assert index.db.execute("SELECT lat, lon, dated, taken FROM images").fetchone() == (None,) * 4
    index.set_when_where(1, datetime(2023, 7, 1), "photo", LISBON)  # a read that finishes late
    assert index.db.execute("SELECT lat, dated FROM images").fetchone() == (None, None)
    index.db.close()
    raw = (lib / ".localsort" / "index.sqlite").read_bytes()
    assert np.float64(LISBON[0]).tobytes()[::-1] not in raw
    assert ReviewApp(lib, []).moments()["photos"] == []


def test_the_bundled_map_is_complete():
    import gzip

    world = json.loads(gzip.decompress((places.DATA / "world.json.gz").read_bytes()))
    assert len(world["low"]["land"]) > 200 and len(world["high"]["land"]) > 300
    assert any(c[0] == "France" for c in world["countries"]) and len(world["cities"]) > 5000
    assert "GeoNames" in (places.DATA / "SOURCES.txt").read_text()
