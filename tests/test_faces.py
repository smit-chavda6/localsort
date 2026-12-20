import json
import threading
import zlib
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from localsort import faces as F
from localsort.organizer import (
    Index, SortOptions, empty_trash, lock_image, sort_images, trash_image,
)
from localsort.review_server import ReviewApp, start_server
from localsort.vault import Vault

from test_localsort import FakeClassifier
from test_review import req

# Each "person" is a direction in face space; photos add a little noise.
PEOPLE = {"amira": 0, "ben": 1, "chen": 2, "dana": 3}


def unit(v):
    v = np.asarray(v, np.float32)
    return v / np.linalg.norm(v)


class FakeFaceEngine:
    """Reads who is in a photo from its file name: 'amira_ben_2.png' has two faces."""

    def faces(self, img):
        stem = Path(img.filename).stem
        out = []
        for k, name in enumerate(p for p in stem.split("_") if p in PEOPLE):
            # zlib.crc32, not hash(): Python randomises hash() on every run,
            # which made this test pass or fail by chance.
            rng = np.random.default_rng(zlib.crc32(stem.encode()) + k)
            v = np.zeros(16, np.float32)
            v[PEOPLE[name]] = 1.0
            v += rng.normal(0, 0.15, 16).astype(np.float32)
            out.append({"box": (0.1 + 0.4 * k, 0.2, 0.3, 0.4), "score": 0.95,
                        "embedding": unit(v)})
        return out


def make_photos(folder: Path, names, shade=40):
    folder.mkdir(parents=True, exist_ok=True)
    for i, n in enumerate(names):
        Image.new("RGB", (120, 90), (i * 9 % 255, shade, 90)).save(folder / f"{n}.png")


@pytest.fixture
def library(tmp_path):
    make_photos(tmp_path / "in", ["amira_1", "amira_2", "amira_ben_3", "ben_4", "chen_5",
                                  "beach_6"])
    dest = tmp_path / "Sorted"
    sort_images(tmp_path / "in", dest, FakeClassifier(), SortOptions(ocr=False))
    index = Index(dest)
    return tmp_path, dest, index


def groups(index):
    out = {}
    for p in F.list_people(index):
        names = sorted(Path(index.get(i)["dest"]).stem for i, _ in F.person_photos(index, p["id"]))
        out[p["id"]] = names
    return out


def person_with(index, stem):
    for pid, names in groups(index).items():
        if stem in names and all(stem.split("_")[0] in n for n in names):
            return pid
    raise AssertionError(stem)


def test_groups_people_and_leaves_one_offs_alone(library):
    tmp, dest, index = library
    res = F.scan(index, FakeFaceEngine())
    assert res["scanned"] == 6 and res["faces"] == 6
    assert sorted(groups(index).values()) == [
        ["amira_1", "amira_2", "amira_ben_3"],
        ["amira_ben_3", "ben_4"],
    ]  # chen appears once: no group; beach has no faces


def test_new_photos_join_existing_people_and_old_ones_are_not_rescanned(library):
    tmp, dest, index = library
    F.scan(index, FakeFaceEngine())
    amira = person_with(index, "amira_1")
    F.name_person(index, amira, "Amira")
    make_photos(tmp / "in2", ["amira_7", "chen_8"], shade=140)
    sort_images(tmp / "in2", dest, FakeClassifier(), SortOptions(ocr=False))
    res = F.scan(index, FakeFaceEngine())
    assert res["scanned"] == 2  # only the new photos
    g = groups(index)
    assert "amira_7" in g[amira]
    assert ["chen_5", "chen_8"] in g.values()  # chen now has two photos: a group


def test_names_are_searchable(library):
    tmp, dest, index = library
    F.scan(index, FakeFaceEngine())
    F.name_person(index, person_with(index, "ben_4"), "Ben Okafor")
    found = sorted(Path(r["dest"]).stem for r, _ in index.search("okafor"))
    assert found == ["amira_ben_3", "ben_4"]


def test_not_this_person_is_remembered(library):
    tmp, dest, index = library
    F.scan(index, FakeFaceEngine())
    amira = person_with(index, "amira_1")
    face_id = next(f for i, f in F.person_photos(index, amira)
                   if Path(index.get(i)["dest"]).stem == "amira_2")
    F.not_this_person(index, face_id)
    F.group_faces(index)  # regrouping must not put it back
    assert "amira_2" not in groups(index)[amira]


def test_merge_and_same_name_join_groups(library):
    tmp, dest, index = library
    F.scan(index, FakeFaceEngine())
    a, b = person_with(index, "amira_1"), person_with(index, "ben_4")
    F.name_person(index, a, "Amira")
    F.name_person(index, b, "Amira")  # same name: same person
    assert len(F.list_people(index)) == 1
    assert F.list_people(index)[0]["name"] == "Amira"
    with pytest.raises(KeyError):
        F.merge_people(index, a, 999)


def test_face_data_is_deleted_for_locked_and_deleted_photos_and_on_forget(library):
    tmp, dest, index = library
    F.scan(index, FakeFaceEngine())
    rows = {Path(r["dest"]).stem: r["id"] for r in index.list_images()}
    Vault(dest).create("velvet tractor ocean lamp", scrypt_n=2 ** 12)
    lock_image(dest, index, rows["ben_4"], Vault(dest))
    trash_image(dest, index, rows["amira_1"])
    empty_trash(dest)
    index = Index(dest)
    left = {i for (i,) in index.db.execute("SELECT DISTINCT image_id FROM faces")}
    assert rows["ben_4"] not in left and rows["amira_1"] not in left
    assert all(i not in left for i in (rows["ben_4"], rows["amira_1"]))
    assert F.unscanned(index) == []  # locked photos are never scanned again
    n = F.forget_all(index)
    assert n > 0 and index.db.execute("SELECT COUNT(*) FROM faces").fetchone()[0] == 0
    assert F.list_people(index) == []


def test_watcher_groups_faces_when_asked(tmp_path):
    import os

    from localsort.watch import Watcher

    src = tmp_path / "in"
    make_photos(src, ["dana_1", "dana_2"])
    for p in src.iterdir():
        os.utime(p, (1, 1))
    w = Watcher([src], tmp_path / "Sorted", FakeClassifier(), SortOptions(ocr=False),
                face_engine=FakeFaceEngine())
    w.scan_once()
    assert list(groups(w.index).values()) == [["dana_1", "dana_2"]]


def test_review_screen_people_endpoints(library):
    tmp, dest, index = library
    F.scan(index, FakeFaceEngine())
    app = ReviewApp(dest, ["Food"])
    srv, _ = start_server(app)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port, token, H = srv.server_address[1], app.token, {"X-LocalSort": "1"}
    try:
        res = json.loads(req(port, "GET", f"/{token}/api/people")[2])
        assert res["enabled"] and len(res["people"]) == 2
        pid = res["people"][0]["id"]
        status, h, data = req(port, "GET", f"/{token}/face/{res['people'][0]['cover_face']}")
        assert status == 200 and data[:2] == b"\xff\xd8"
        person = json.loads(req(port, "GET", f"/{token}/api/people/{pid}")[2])
        assert len(person["images"]) == 3 and person["others"]
        assert req(port, "POST", f"/{token}/api/people/{pid}/name", {"name": "Amira"})[0] == 403
        assert req(port, "POST", f"/{token}/api/people/{pid}/name", {"name": "Amira"}, H)[0] == 200
        assert req(port, "POST", f"/{token}/api/people/{pid}/name", {"name": 5}, H)[0] == 400
        assert req(port, "GET", f"/{token}/api/people/99999")[0] == 404
        assert req(port, "GET", f"/{token}/face/99999")[0] == 404
        face = person["images"][0]["face_id"]
        assert req(port, "POST", f"/{token}/api/faces/{face}/not-this-person", {}, H)[0] == 200
        other = person["others"][0]["id"]
        assert req(port, "POST", f"/{token}/api/people/{other}/merge", {"into": pid}, H)[0] == 200
        assert len(json.loads(req(port, "GET", f"/{token}/api/people")[2])["people"]) == 1
        summary = json.loads(req(port, "GET", f"/{token}/api/summary")[2])
        assert summary["people"] == 1
    finally:
        srv.shutdown()
        srv.server_close()


# ------------------------------------------------------------------ real models
skimage = pytest.importorskip("skimage")


@pytest.mark.skipif(not F.models_installed(), reason="face models not downloaded")
def test_real_models_find_and_match_a_face(tmp_path):
    from localsort import privacy

    data = Path(skimage.__file__).parent / "data"
    img = Image.open(data / "astronaut.png").convert("RGB")
    privacy.enable_offline_mode()
    try:
        engine = F.FaceEngine()
        found = engine.faces(img)
        flipped = engine.faces(img.transpose(Image.FLIP_LEFT_RIGHT).resize((400, 400)))
        nobody = engine.faces(Image.open(data / "coffee.png"))
    finally:
        privacy.disable_offline_mode()
    assert len(found) == 1 and len(flipped) == 1 and nobody == []
    x, y, w, h = found[0]["box"]
    assert 0.2 < x + w / 2 < 0.6 and y + h / 2 < 0.5  # her face, upper middle
    assert float(found[0]["embedding"] @ flipped[0]["embedding"]) > F.SAME_PERSON


def test_searching_a_name_shows_the_person_not_lookalikes(library):
    tmp, dest, index = library
    F.scan(index, FakeFaceEngine())

    class EverythingLooksLikeIt:  # picture search that would match every photo
        def search(self, index, query, **kw):
            return [(r["id"], 0.05) for r in index.list_images()], []

        def invalidate(self):
            pass

    app = ReviewApp(dest, ["Food"])
    app.pictures = EverythingLooksLikeIt()
    F.name_person(app.index, person_with(app.index, "ben_4"), "Ben Okafor")
    res = app.search("ben")
    assert [p["name"] for p in res["people"]] == ["Ben Okafor"]
    assert res["pictures"] == [] and res["maybe"] == []  # no guessing at strangers
    assert sorted(i["name"] for i in res["text"]) == ["amira_ben_3.png", "ben_4.png"]
    assert app.search("sunset")["pictures"]  # other words still search pictures
