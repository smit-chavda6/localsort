"""Favourites, turning and cropping, trips, search filters, best shot, and the
parts of the app that are downloaded only when you ask."""

import io
import json
import time
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from localsort import bestshot, edit, faces, find, trips
from localsort.organizer import Index, empty_trash, file_sha256, trash_image
from localsort.quality import analyze
from localsort.review_server import ReviewApp

GOA, PUNE, DELHI = (15.55, 73.75), (18.52, 73.86), (28.61, 77.21)


def picture(path: Path, size=(400, 300), exif=True) -> Path:
    """Red top left, green top right, blue bottom left, white bottom right."""
    w, h = size
    im = Image.new("RGB", size, "white")
    im.paste((220, 0, 0), (0, 0, w // 2, h // 2))
    im.paste((0, 200, 0), (w // 2, 0, w, h // 2))
    im.paste((0, 0, 220), (0, h // 2, w // 2, h))
    e = Image.Exif()
    if exif:
        e[0x0132] = "2024:03:12 10:00:00"
        e[0x010F] = "Camera"
        e.get_ifd(0x8769)[0x9003] = "2024:03:12 10:00:00"
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, quality=95, exif=e) if path.suffix != ".gif" else im.save(path)
    return path


def add(index: Index, dest: Path, name: str, taken="2024-03-12T10:00:00", at=None, category="Nature/Trees",
        dated="photo", **size) -> int:
    path = picture(dest / category / name, **size)
    with Image.open(path) as im:
        q = analyze(im)
    return index.db.execute(
        "INSERT INTO images(run_id, source, dest, sha256, category, confidence, scores, taken, action, created,"
        " sharpness, width, height, size, pixsig, lat, lon, dated)"
        " VALUES ('r','',?,?,?,.9,'{}',?,'copied',0,?,?,?,?,?,?,?,?)",
        (str(path), file_sha256(path), category, taken, q["sharpness"], q["width"], q["height"],
         path.stat().st_size, q["pixsig"], *(at or (None, None)), dated)).lastrowid


@pytest.fixture
def lib(tmp_path):
    index = Index(tmp_path / "lib")
    return index, tmp_path / "lib"


def app_of(index, dest) -> ReviewApp:
    index.commit()
    return ReviewApp(dest, ["Nature/Trees"])


def colour(path, x, y):
    with Image.open(path) as im:
        r, g, b = im.convert("RGB").getpixel((round(x * (im.width - 1)), round(y * (im.height - 1))))
    return "w" if min(r, g, b) > 150 else "rgb"[int(np.argmax((r, g, b)))]


# --- favourites -----------------------------------------------------------------
def test_favourites(lib):
    index, dest = lib
    a, b = add(index, dest, "a.jpg"), add(index, dest, "b.jpg", size=(410, 300))
    app = app_of(index, dest)
    assert app.favourite(a, True)["favourite"]
    assert [p["id"] for p in app.images("favourites", None)] == [a] and app.summary()["favourites"] == 1
    r = app.batch({"action": "favourite", "ids": [a, b]})
    assert r["done"] == [b]  # undoing this must not take the heart off the first
    app.batch({"action": "unfavourite", "ids": [a, b]})
    assert not app.images("favourites", None)


# --- turning and cropping ----------------------------------------------------------
def test_turn_and_crop_keep_the_original(lib):
    index, dest = lib
    a = add(index, dest, "a.jpg")
    path = Path(index.get(a)["dest"])
    first = path.read_bytes()
    app = app_of(index, dest)
    p, before = app.edit(a, {"turn": 90, "crop": None})  # clockwise: bottom left comes to the top left
    assert before is None and (p["width"], p["height"]) == (300, 400) and p["edited"]["turn"] == 90
    assert [colour(path, *c) for c in ((.2, .2), (.8, .2), (.2, .8), (.8, .8))] == list("brwg")
    assert edit.original_of(dest, a).read_bytes() == first
    # Again, from the original: only the red corner.
    p, before = app.edit(a, {"turn": 0, "crop": [0, 0, .4, .4]})
    assert before == {"turn": 90, "crop": None} and (p["width"], p["height"]) == (160, 120)
    assert {colour(path, x, y) for x in (.1, .9) for y in (.1, .9)} == {"r"}
    with Image.open(path) as im:  # the date stays; no small preview of the whole picture
        e = im.getexif()
        assert e.get_ifd(0x8769)[0x9003] == "2024:03:12 10:00:00" and not e.get_ifd(0x0201) and not e.get_ifd(1)
    p, _ = app.edit(a, None)
    assert path.read_bytes() == first and p["edited"] is None and edit.original_of(dest, a) is None


def test_a_sideways_phone_photo_turns_the_right_way(lib):
    index, dest = lib
    a = add(index, dest, "a.jpg")
    path = Path(index.get(a)["dest"])
    with Image.open(path) as im:
        e = im.getexif()
        e[0x0112] = 6  # shown turned clockwise
        im.save(path, quality=95, exif=e)
    app = app_of(index, dest)
    app.edit(a, {"turn": 270, "crop": None})
    assert [colour(path, *c) for c in ((.2, .2), (.8, .2), (.2, .8), (.8, .8))] == list("rgbw")


@pytest.mark.parametrize("name,ending", [("a.png", ".png"), ("a.webp", ".webp"), ("a.bmp", ".bmp"),
                                         ("a.gif", ".png"), ("a.tif", ".tif"), ("a.heic", ".jpg")])
def test_other_kinds_of_file(lib, name, ending):
    index, dest = lib
    if name.endswith("heic"):
        pytest.importorskip("pillow_heif").register_heif_opener()
    a = add(index, dest, name)
    path = Path(index.get(a)["dest"])
    first = path.read_bytes()
    app = app_of(index, dest)
    app.edit(a, {"turn": 180, "crop": None})
    now = Path(index.get(a)["dest"])
    assert now.suffix == ending and colour(now, .2, .2) == "w" and (now == path or not path.exists())
    app.edit(a, None)
    assert Path(index.get(a)["dest"]) == path and path.read_bytes() == first
    assert not list(dest.rglob("*.part"))


def test_bad_edits_change_nothing(lib):
    index, dest = lib
    a = add(index, dest, "a.jpg")
    path = Path(index.get(a)["dest"])
    first = path.read_bytes()
    app = app_of(index, dest)
    for bad in ({"turn": 45}, {"crop": [0, 0, 0, 1]}, {"crop": [0, 0, .001, .001]}, {"crop": "x"}, {"turn": "90"}):
        with pytest.raises(ValueError):
            app.edit(a, bad)
    assert path.read_bytes() == first and edit.original_of(dest, a) is None
    assert app.edit(a, {"turn": 0, "crop": [0, 0, 1, 1]})[0]["edited"] is None  # nothing to do


def test_faces_follow_an_edit_and_come_back():
    box, turn, crop = (.1, .2, .2, .1), {"turn": 90, "crop": None}, {"turn": 270, "crop": [.5, .5, .5, .5]}
    assert edit.map_box(box, None, turn) == pytest.approx((.7, .1, .1, .2))
    there = edit.map_box(edit.map_box(box, None, turn), turn, crop)
    assert edit.map_box(there, crop, None) == pytest.approx(box)


def test_a_face_cropped_away_is_hidden_until_the_original_is_back(lib):
    index, dest = lib
    a = add(index, dest, "a.jpg")
    faces.store_faces(index, a, [{"box": (.7, .7, .2, .2), "score": .9, "embedding": np.ones(128, np.float32)}])
    index.db.execute("INSERT INTO people(id, name) VALUES (1, 'Asha')")
    index.db.execute("UPDATE faces SET person_id=1")
    app = app_of(index, dest)
    app.edit(a, {"turn": 0, "crop": [0, 0, .5, .5]})
    assert faces.list_people(index) == [] and app.face_crop(1) is None
    app.edit(a, None)
    assert [p["name"] for p in faces.list_people(index)] == ["Asha"]


def test_an_edited_photo_is_locked_with_its_original(lib):
    index, dest = lib
    a = add(index, dest, "a.jpg")
    first = Path(index.get(a)["dest"]).read_bytes()
    app = app_of(index, dest)
    app.edit(a, {"turn": 90, "crop": None})
    app.favourite(a, True)
    app.vault.create("correct horse battery")
    app.lock_photo(a)
    assert edit.original_of(dest, a) is None
    for f in dest.rglob("*"):  # nothing readable is left of either
        assert not f.is_file() or b"\xff\xd8\xff" not in f.read_bytes()[:3]
    row = index.db.execute("SELECT favourite, edited FROM images").fetchone()
    assert row == (0, None)
    app.unlock_vault("correct horse battery")
    p = app.unlock_photo(a)
    assert p["favourite"] and p["edited"] == {"turn": 90, "crop": None}
    assert not list(dest.rglob("*.original"))
    app.edit(a, None)
    assert Path(index.get(a)["dest"]).read_bytes() == first


def test_emptying_the_trash_deletes_the_original_too(lib):
    index, dest = lib
    a = add(index, dest, "a.jpg")
    app = app_of(index, dest)
    app.edit(a, {"turn": 90, "crop": None})
    trash_image(dest, index, a)
    assert edit.original_of(dest, a)
    empty_trash(dest)
    assert edit.original_of(dest, a) is None


# --- trips -------------------------------------------------------------------------
def year_at_home(index, dest):
    """Photos in Pune on 28 days over the year."""
    return [add(index, dest, f"h{d}.jpg", (datetime(2024, 1, 5, 18) + timedelta(days=11 * d)).isoformat(), PUNE)
            for d in range(30) if d not in (6, 15)]  # away then


def goa(index, dest, day="2024-03-10", n=8):
    start = datetime.fromisoformat(day + "T09:00:00")
    return [add(index, dest, f"{day}g{i}.jpg", (start + timedelta(hours=7 * i)).isoformat(), GOA) for i in range(n)]


def test_a_trip_is_found_with_photos_without_a_place(lib):
    index, dest = lib
    year_at_home(index, dest)
    ids = goa(index, dest)
    inside = add(index, dest, "camera.jpg", "2024-03-11T12:34:00")
    add(index, dest, "sent.jpg", "2024-03-11T12:35:00", dated="file")
    got = trips.all_groups(index)
    assert len(got) == 1 and set(got[0]["ids"]) == {*ids, inside}
    assert got[0]["kind"] == "trip" and got[0]["places"][0]["region"] == "Goa"
    assert got[0]["start"].startswith("2024-03-10")


def test_two_visits_are_two_trips_and_joining_can_be_undone(lib):
    index, dest = lib
    year_at_home(index, dest)
    goa(index, dest)
    goa(index, dest, "2024-06-20", 6)
    app = app_of(index, dest)
    a, b = (t["id"] for t in app.trips()["trips"])
    r = app.change_trip({"what": "join", "trips": [a, b]})
    one, = app.trips()["trips"]
    assert one["photos"] == 14 and one["id"] == r["id"]
    app.change_trip({"undo": r["undo"]})
    assert [t["photos"] for t in app.trips()["trips"]] == [6, 8]


def test_your_name_stays_and_new_photos_join(lib):
    index, dest = lib
    year_at_home(index, dest)
    ids = goa(index, dest)
    app = app_of(index, dest)
    trip = app.change_trip({"what": "rename", "trips": [app.trips()["trips"][0]["id"]], "name": "  Asha's  wedding "})["id"]
    new = add(app.index, dest, "late.jpg", "2024-03-12T20:00:00", GOA)
    app.index.commit()
    app._changed()
    got = app.trip(trip)
    assert got["trip"]["name"] == "Asha's wedding" and {p["id"] for p in got["images"]} == {*ids, new}
    app.change_trip({"what": "take-out", "trips": [trip], "photos": [new]})
    app._changed()
    assert new not in {p["id"] for p in app.trip(trip)["images"]}
    trip = app.change_trip({"what": "hide", "trips": [trip]})["id"]
    assert [t["hidden"] for t in app.trips()["trips"]] == [True]
    assert app.change_trip({"what": "show", "trips": [trip]})["id"] == trip
    items, label, _ = app.export_items({"trip": [trip]})
    assert len(items) == 8 and label == "Asha's wedding"


def test_a_busy_day_is_an_event_and_a_usual_one_is_not(lib):
    index, dest = lib
    year_at_home(index, dest)
    party = [add(index, dest, f"p{i}.jpg", (datetime(2024, 5, 4, 20) + timedelta(minutes=25 * i)).isoformat(), PUNE,
                 category="Events/Birthdays") for i in range(16)]  # past midnight
    got, = trips.all_groups(index)
    assert got["kind"] == "event" and set(party) <= set(got["ids"]) and got["subject"] == "Events/Birthdays"


def test_private_photos_are_in_no_trip_and_on_no_cover(lib):
    index, dest = lib
    year_at_home(index, dest)
    ids = goa(index, dest)
    paper = add(index, dest, "pass.jpg", "2024-03-10T10:00:00", GOA, category="Documents/IDs")
    index.db.execute("UPDATE images SET category='_Review' WHERE id=?", (ids[0],))
    app = app_of(index, dest)
    t, = app.trips()["trips"]
    assert t["photos"] == 8 and paper not in t["covers"] and ids[0] not in t["covers"]


# --- search filters -----------------------------------------------------------------
@pytest.fixture
def finder(lib):
    index, dest = lib
    ids = {"mum": add(index, dest, "x.jpg", at=GOA), "old": add(index, dest, "y.jpg", "2020-01-01T10:00:00", at=GOA),
           "far": add(index, dest, "z.jpg", at=DELHI, category="Travel/Beaches")}
    faces.ensure_tables(index.db)
    index.db.execute("INSERT INTO people(id, name) VALUES (1, 'Mum'), (2, 'Ben Okafor')")
    for i in (ids["mum"], ids["old"]):
        faces.store_faces(index, i, [{"box": (.4, .4, .2, .2), "score": .9, "embedding": np.ones(128, np.float32)}])
    index.db.execute("UPDATE faces SET person_id=1")
    faces.store_faces(index, ids["far"], [{"box": (.4, .4, .2, .2), "score": .9, "embedding": np.ones(128, np.float32)}])
    index.db.execute("UPDATE faces SET person_id=2 WHERE person_id IS NULL")
    return app_of(index, dest), ids


def test_filters_are_read_from_the_words(finder):
    app, ids = finder
    f, words = find.read(app.index, "Mum, beach, 2024")
    assert (f.people, f.year, words) == ([1], 2024, "beach")
    f, words = find.read(app.index, "sunset in Goa with ben")
    assert f.place.endswith("|India") and "Goa" in f.place and f.people == [2] and words == "sunset"
    f, words = find.read(app.index, "a receipt from 1987")  # no photos then: just words
    assert not f and words == "a receipt from 1987"


def test_filters_together(finder):
    app, ids = finder
    found = lambda q, **f: [p["id"] for p in app.search(q, find.Filters(**f), read=True)["pictures"]]  # noqa: E731
    assert set(found("mum")) == {ids["mum"], ids["old"]} and found("mum 2024") == [ids["mum"]]
    assert found("", folder="Travel") == [ids["far"]] and found("", place="||India", year=2020) == [ids["old"]]
    assert found("", people=[1, 2]) == []
    assert app.search("ben delhi 2020", read=True)["filters"] is None  # nothing fits all three
    items, _, _ = app.export_items({"place": ["||India"], "year": ["2020"]})
    assert [i["id"] for i in items] == [ids["old"]]
    opts = app.filter_options()
    assert [p["name"] for p in opts["people"]] == ["Mum", "Ben Okafor"] and opts["years"][0] == {"year": 2024, "photos": 2}


def test_words_and_filters_together(finder):
    app, ids = finder
    app.index.set_text(ids["mum"], "GROCERY MART")
    app.index.set_text(ids["far"], "GROCERY MART")
    app.index.commit()
    assert [p["id"] for p in app.search("grocery mum", read=True)["text"]] == [ids["mum"]]


# --- best shot ------------------------------------------------------------------------
def look(detail, *open_):
    return {"v": 1, "detail": detail, "faces": [[.3 + .3 * i, .4, .1, o] for i, o in enumerate(open_)]}


def shot(i, judged, **more):
    return {"id": i, "judged": judged, "width": 4000, "height": 3000, "size": 10, "favourite": False, **more}


def test_closed_eyes_only_count_against_the_same_face_open():
    keep, notes = bestshot.rank([shot(1, look(100, .05, .9)), shot(2, look(90, .95, .9))])
    assert keep == 2 and notes[1] == ["eyes", "sharpest"] and notes[2] == []
    # Eyes that look closed in every shot are just that person's eyes.
    keep, notes = bestshot.rank([shot(1, look(100, .05)), shot(2, look(90, .3))])
    assert keep == 1 and "eyes" not in notes[1]


def test_the_sharpest_wins_and_small_copies_lose():
    assert bestshot.rank([shot(1, look(30)), shot(2, look(100))])[0] == 2
    assert bestshot.rank([shot(1, look(100), width=800, height=600), shot(2, look(60))])[0] == 2
    assert bestshot.rank([shot(1, None), shot(2, None)])[0] == 1  # not looked at yet


def test_moments_need_time_and_likeness(lib, monkeypatch):
    from localsort.model import EMBED_MODEL

    index, dest = lib
    v = np.eye(4, dtype=np.float32)
    def one(name, at, vec):
        i = add(index, dest, name, at)
        index.db.execute("UPDATE images SET embedding=?, embed_model=? WHERE id=?", (vec.tobytes(), EMBED_MODEL, i))
        return i
    a = one("a.jpg", "2024-03-12T10:00:00", v[0])
    b = one("b.jpg", "2024-03-12T10:00:30", v[0] + .1 * v[1])
    one("other.jpg", "2024-03-12T10:00:40", v[2])
    one("later.jpg", "2024-03-12T10:05:00", v[0])
    assert bestshot.moments(index) == [[a, b]]
    app = app_of(index, dest)
    assert app.summary()["best_shots"] == 1
    monkeypatch.setattr(bestshot, "judge", lambda index, i, path, lock: index.db.execute(
        "UPDATE images SET judged=? WHERE id=?", (json.dumps(look(100 if i == b else 20)), i)))
    assert app.best_shots()["left"] == 2
    for _ in range(100):
        got = app.best_shots()
        if not got["left"]:
            break
        time.sleep(0.02)  # it looks at them in the background
    g, = got["groups"]
    assert g["keep"] == b and g["notes"] == {a: ["soft"], b: ["sharpest"]}
    app.not_duplicates([a, b])
    assert app.best_shots()["groups"] == []


def test_the_real_eye_models_run():
    got = bestshot.shared().look(Image.new("RGB", (640, 480), "grey"))
    assert got["faces"] == [] and got["detail"] == 0


# --- downloaded only when asked for --------------------------------------------------------
def test_optional_parts_are_never_fetched_unasked(tmp_path, monkeypatch):
    from localsort.desktop import Shell

    monkeypatch.setenv("LOCALSORT_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(Shell, "model_ready", lambda self: True)
    s = Shell()
    asked = []
    monkeypatch.setattr(Shell, "_download", lambda self, job, part="model": asked.append(part))
    s.open_library(tmp_path / "lib")
    for what in ("faces", "ai-scan"):
        with pytest.raises(ValueError, match="Download"):
            s.post(what, {})
    s.post("settings", {"faces": True})
    assert asked == [] and not s.state()["faces_ready"] and not s.state()["ai_ready"]
    s.post("download", {"part": "ai"})
    while s.job.state == "running":
        pass
    assert asked == ["ai"]
    with pytest.raises(ValueError):
        s.post("download", {"part": "../x"})
    s.stop_watching()


def test_setup_fetches_only_the_part(tmp_path, monkeypatch):
    from localsort import setup_model
    from localsort.setup_model import download_model

    urls = []
    def fake(url, target, progress=None):
        urls.append(url)
        target.write_bytes(b"x")
    monkeypatch.setattr(setup_model, "fetch", fake)
    with pytest.raises(RuntimeError, match="Checksum"):
        download_model(tmp_path / "m", faces_dir=tmp_path / "f", ai_dir=tmp_path / "a", parts=("faces",), log=lambda m: None)
    assert len(urls) == 1 and "yunet" in urls[0] and not list((tmp_path / "f").iterdir())
