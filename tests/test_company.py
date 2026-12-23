"""Learning your folders, photos in two folders, and photos taken together."""

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from localsort.categories import DEFAULT_CATEGORIES
from localsort.company import file_together, folder_of_company, second_folder
from localsort.export import select
from localsort.learning import Lessons
from localsort.model import EMBED_MODEL, Classifier, Prediction
from localsort.organizer import (
    Index, SortOptions, refile_unchecked, review_image, sort_images, trash_image, undo_review,
)
from localsort.review_server import ReviewApp


# --- two folders -------------------------------------------------------------------
def test_second_folder_needs_a_good_fit_and_is_never_private():
    assert second_folder({"Travel/Bridges": .6, "Nature/Water": .3}, "Travel/Bridges") == "Nature/Water"
    assert second_folder({"Travel/Bridges": .8, "Nature/Water": .1}, "Travel/Bridges") is None
    assert second_folder({"Travel/Bridges": .6, "Documents/IDs": .3}, "Travel/Bridges") is None
    assert second_folder({"Documents/IDs": .6, "Nature/Water": .3}, "Documents/IDs") is None
    assert second_folder({"_Review": .6, "Nature/Water": .3}, "_Review") is None


class River:
    """Every photo is a bridge over a river."""

    def classify(self, images):
        return [Prediction("Travel/Bridges", .6, {"Travel/Bridges": .6, "Nature/Water": .35}) for _ in images]


def photos(folder: Path, n: int, times=None):
    folder.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        im = Image.new("RGB", (64, 48), (i * 9 % 250, 90, 40))
        exif = Image.Exif()
        if times:
            exif.get_ifd(0x8769)[36867] = times[i]
        im.save(folder / f"p{i:02}.jpg", exif=exif)


@pytest.fixture
def two(tmp_path):
    photos(tmp_path / "in", 3)
    sort_images(tmp_path / "in", tmp_path / "lib", River(), SortOptions(ocr=False))
    return tmp_path / "lib"


def test_listed_twice_saved_once(two):
    index = Index(two)
    assert [i["also"] for i in index.list_images()] == [["Nature/Water"]] * 3
    assert len(list(two.rglob("*.jpg"))) == 3
    assert not (two / "Nature").exists()
    assert len(index.list_images(category="Nature/Water", also=True)) == 3
    assert len(index.list_images(category="Nature", also=True)) == 3
    assert index.list_images(category="Nature/Water") == []
    assert len(select(index, ["Nature"])) == 3
    app = ReviewApp(two, [])
    s = app.summary()
    assert s["total"] == 3
    assert s["counts"]["Nature/Water"]["total"] == 3 and s["mains"] == {"Travel": 3, "Nature": 3}
    assert {f["name"]: f["total"] for f in app.library()["folders"]} == {"Travel": 3, "Nature": 3}


def test_two_folders_can_be_switched_off(two):
    app = ReviewApp(two, [])
    first = app.index.list_images()[0]["id"]
    app.also(first, "Vehicles/Boats", True)
    app.index.auto_also = False
    assert app.index.get(first)["also"] == ["Vehicles/Boats"]  # what you chose yourself stays
    assert "Nature/Water" not in app.summary()["counts"]
    app.index.auto_also = True
    assert app.index.get(first)["also"] == ["Nature/Water", "Vehicles/Boats"]


def test_what_you_take_out_stays_out_and_moving_ends_the_suggestion(two):
    app = ReviewApp(two, [])
    a, b, c = (i["id"] for i in app.index.list_images())
    app.also(a, "Nature/Water", False)
    app.index.suggest_second(a)
    assert app.index.get(a)["also"] == []
    review_image(two, app.index, b, "Nature/Water")
    assert app.index.get(b)["also"] == []
    undo_review(two, app.index, b, "Travel/Bridges", False, None)
    assert app.index.get(b)["also"] == ["Nature/Water"]
    trash_image(two, app.index, c)
    assert app.summary()["counts"]["Nature/Water"]["total"] == 1
    with pytest.raises(ValueError):
        app.also(a, "Travel/Bridges", True)
    with pytest.raises(ValueError):
        app.also(c, "Nature/Water", True)  # it is in the trash


def test_undoing_a_new_sort_brings_back_the_second_folder(two):
    class Boats(River):
        def classify_embeddings(self, emb):
            return [Prediction("Vehicles/Boats", .6, {"Vehicles/Boats": .6, "Travel/Cities": .4})]

    app = ReviewApp(two, [])
    app.index.db.execute("UPDATE images SET embedding=?, embed_model=?", (np.ones(768, np.float32).tobytes(), EMBED_MODEL))
    app.also(app.index.list_images()[0]["id"], "Vehicles/Boats", True)
    was = {i["id"]: (i["category"], i["also"]) for i in app.index.list_images()}
    moved = refile_unchecked(two, app.index, Boats(), SortOptions())
    assert len(moved) == 3 and {tuple(i["also"]) for i in app.index.list_images()} == {("Travel/Cities",)}
    assert not app.batch({"action": "undo", "items": moved})["failed"]
    assert {i["id"]: (i["category"], i["also"]) for i in app.index.list_images()} == was


def test_undo_gives_back_a_suggestion_not_a_choice(two):
    app = ReviewApp(two, [])
    a = app.index.list_images()[0]["id"]
    app.also(a, "Nature/Water", False)
    app.also(a, "Nature/Water", True, undo=True)
    app.also(a, "Vehicles/Boats", True)
    app.also(a, "Vehicles/Boats", False, undo=True)
    assert app.index.db.execute("SELECT category, origin FROM also WHERE image_id=?", (a,)).fetchall() \
        == [("Nature/Water", "auto")]


def test_older_library_gets_second_folders(two):
    index = Index(two)
    index.db.execute("DROP TABLE also")
    index.db.execute("PRAGMA user_version = 0")
    index.commit()
    index.db.close()
    assert [i["also"] for i in Index(two).list_images()] == [["Nature/Water"]] * 3


# --- taken together ----------------------------------------------------------------
class Outing:
    """The first photos are clearly beach; the last one LocalSort can't tell."""

    def __init__(self, own=.2):
        self.own, self.seen = own, 0

    def classify(self, images):
        out = []
        for _ in images:
            self.seen += 1
            out.append(Prediction("Travel/Beaches", .9, {"Travel/Beaches": .9}) if self.seen <= 4 else
                       Prediction("Nature/Sky", .3, {"Nature/Sky": .3, "Travel/Beaches": self.own}))
        return out


def outing(tmp_path, last="2024:07:01 10:40:00", own=.2, **opts):
    photos(tmp_path / "in", 5, [f"2024:07:01 10:{m}0:00" for m in range(4)] + [last])
    run = sort_images(tmp_path / "in", tmp_path / "lib", Outing(own), SortOptions(ocr=False, **opts))
    index = Index(tmp_path / "lib")
    return index, run, next(i for i in index.list_images() if i["dest"].endswith("p04.jpg"))


def test_unsure_photo_goes_with_its_company(tmp_path):
    index, run, item = outing(tmp_path)
    assert item["category"] == "Travel/Beaches" and item["together"] and not item["reviewed"]
    assert Path(item["dest"]).is_file()
    assert not list((tmp_path / "lib").rglob("_Review/**/*.jpg"))
    r = next(r for r in run.results if r.source.name == "p04.jpg")
    assert (r.category, str(r.dest)) == ("Travel/Beaches", item["dest"])


@pytest.mark.parametrize("why", [
    {"last": "2024:07:01 14:00:00"},  # taken hours later
    {"own": .01},                     # the folder doesn't suit it at all
    {"together": False},              # switched off
])
def test_unsure_photo_stays_unsure(tmp_path, why):
    _, _, item = outing(tmp_path, **why)
    assert item["category"] == "_Review" and not item["together"]


def test_company_uses_only_times_from_the_camera(tmp_path):
    index, _, item = outing(tmp_path, together=False)
    assert folder_of_company(index, item) == "Travel/Beaches"
    index.db.execute("UPDATE images SET dated='file' WHERE id=?", (item["id"],))
    assert folder_of_company(index, item) is None


def test_company_can_be_undone_and_leaves_checked_photos(tmp_path):
    index, _, item = outing(tmp_path, together=False)
    lib = tmp_path / "lib"
    (m,) = file_together(lib, index, .5)
    undo_review(lib, index, m["id"], m["category"], m["reviewed"], m["corrected_from"],
                m["together"], m["suggested"])
    assert index.get(m["id"])["category"] == "_Review" and not index.get(m["id"])["together"]
    index.db.execute("UPDATE images SET reviewed=1 WHERE id=?", (m["id"],))
    assert file_together(lib, index, .5) == []


# --- learning ----------------------------------------------------------------------
class Words:
    """Every description means the same, so only lessons can tell folders apart."""

    def embed_text(self, texts):
        return np.ones((len(texts), 768), dtype=np.float32) / 768 ** .5


def like(k: int, seed: int) -> np.ndarray:
    v = np.random.default_rng(seed).normal(0, .1, 768).astype(np.float32)
    v[k * 40:k * 40 + 40] += 1
    return v / np.linalg.norm(v)


@pytest.fixture
def classifier():
    c = Classifier(DEFAULT_CATEGORIES, model=Words())
    c.add_folders({"Pets/Bruno": ["bruno"]})
    return c


def rows(folder, k, n, start=0):
    return [(like(k, start + i).tobytes(), folder) for i in range(n)]


def test_your_own_folder_is_learned_from_three_photos(classifier):
    assert Lessons.learn(classifier, rows("Pets/Bruno", 3, 2), {"Pets/Bruno"}) is None
    lessons = Lessons.learn(classifier, rows("Pets/Bruno", 3, 3) + rows("Pets/Dogs", 5, 3), {"Pets/Bruno"})
    classifier.lessons = lessons
    got = classifier.classify_embeddings(np.stack([like(3, 99), like(9, 98)]))
    assert got[0].category == "Pets/Bruno" and got[0].confidence > .5
    assert got[1].confidence < .5  # goes to Unsure, not to Bruno
    dogs = list(classifier.names).index("Pets/Dogs")
    assert not lessons.shift[:, dogs].any()  # too few photos to correct the usual folders


def test_usual_folders_wait_for_enough_photos(classifier):
    few = rows("Pets/Dogs", 5, 20) + rows("Pets/Cats", 7, 20)
    assert Lessons.learn(classifier, few) is None
    classifier.lessons = Lessons.learn(classifier, few + rows("Pets/Dogs", 5, 20, 50))
    got = classifier.classify_embeddings(np.stack([like(5, 99), like(7, 98)]))
    assert [p.category for p in got] == ["Pets/Dogs", "Pets/Cats"]


def test_lessons_come_only_from_checked_photos_and_forget_unknown_folders(tmp_path, classifier):
    index = Index(tmp_path)
    for i, (blob, c) in enumerate(rows("Pets/Bruno", 3, 4)):
        index.db.execute("INSERT INTO images (category, action, embedding, embed_model) VALUES (?,'copied',?,?)",
                         (c, blob, EMBED_MODEL))
    index.add_folder("Pets/Bruno", ["bruno"], "yours")
    assert index.lessons(classifier) is None
    index.db.execute("UPDATE images SET reviewed=1")
    assert index.lessons(classifier) is not None
    assert index.lessons(Classifier(DEFAULT_CATEGORIES, model=Words())) is None
