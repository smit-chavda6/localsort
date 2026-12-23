"""Learning what you keep moving, and sorting unchecked photos again."""

import numpy as np
import pytest
from PIL import Image

from localsort.categories import DEFAULT_CATEGORIES
from localsort.discover import idea_folders
from localsort.learning import Habits
from localsort.model import EMBED_MODEL, Classifier, Prediction, known_phrases, known_tuning
from localsort.organizer import Index, SortOptions, refile_unchecked, review_image, sort_images, undo_review


def vec(*xs):
    v = np.zeros(8, dtype=np.float32)
    v[:len(xs)] = xs
    return v / np.linalg.norm(v)


BOAT, LAKE = vec(1, 0, .5), vec(0, 1, .5)


def rows(moved, stayed):
    return ([(v.tobytes(), "Vehicles/Boats", "Nature/Water") for v in moved]
            + [(v.tobytes(), "Nature/Water", None) for v in stayed])


def test_two_moves_make_a_habit_one_does_not():
    assert Habits.from_rows(rows([BOAT], [LAKE])) is None
    h = Habits.from_rows(rows([BOAT, vec(1, .1, .5)], [LAKE, vec(.1, 1, .5)]))
    assert h.folder("Nature/Water", vec(1, .05, .5)) == "Vehicles/Boats"
    assert h.folder("Nature/Water", vec(.05, 1, .5)) is None        # like the ones you left
    assert h.folder("Nature/Water", vec(0, 0, 0, 1)) is None        # like neither
    assert h.folder("Travel/Cities", vec(1, .05, .5)) is None       # you never moved from here


def test_moves_out_of_unsure_are_not_a_habit():
    r = [(BOAT.tobytes(), "Vehicles/Boats", "_Review")] * 3
    assert Habits.from_rows(r) is None


class Colours:
    """Red photos look like boats, green ones like lakes; everything is filed as Water."""

    def __init__(self, category="Nature/Water", confidence=0.9):
        self.category, self.confidence = category, confidence

    def classify(self, images):
        out = []
        for im in images:
            r, g, b = im.convert("RGB").getpixel((0, 0))
            out.append(self.one(vec(r / 255, g / 255, .3, b / 2550)))
        return out

    def one(self, v):
        return Prediction(self.category, self.confidence, {self.category: self.confidence}, embedding=v)

    def classify_embeddings(self, emb):
        return [self.one(v) for v in emb]


def fill(folder, colours):
    folder.mkdir(parents=True, exist_ok=True)
    for i, c in enumerate(colours):
        im = Image.new("RGB", (64, 48), c)
        im.putpixel((63, 47), (i, i, i))
        im.save(folder / f"{c[0]}-{i}.png")


@pytest.fixture
def lib(tmp_path):
    fill(tmp_path / "in", [(250, 0, 0), (240, 0, 30), (0, 250, 0), (0, 240, 30), (0, 230, 60)])
    sort_images(tmp_path / "in", tmp_path / "lib", Colours(), SortOptions(ocr=False))
    return tmp_path / "lib"


def by_colour(index):
    return {i["dest"].rsplit("/", 1)[-1].rsplit("\\", 1)[-1]: i for i in index.list_images()}


def test_sorting_follows_your_habit(tmp_path, lib):
    index = Index(lib)
    for i in index.list_images():
        if "250-0" in i["dest"] or "240-1" in i["dest"]:
            review_image(lib, index, i["id"], "Vehicles/Boats")
    fill(tmp_path / "in2", [(200, 0, 90), (0, 200, 90)])
    run = sort_images(tmp_path / "in2", lib, Colours(), SortOptions(ocr=False))
    got = {r.source.name: (r.category, r.learned) for r in run.results}
    assert got["200-0.png"] == ("Vehicles/Boats", True)
    assert got["0-1.png"] == ("Nature/Water", False)


def test_sorting_again_moves_only_unchecked_photos_and_can_be_undone(lib):
    index = Index(lib)
    items = index.list_images()
    review_image(lib, index, items[0]["id"])                      # checked: stays
    index.db.execute("UPDATE images SET filed_by_text=1 WHERE id=?", (items[1]["id"],))
    review = refile_unchecked(lib, index, Colours("Travel/Beaches"), SortOptions())
    assert {m["id"] for m in review} == {i["id"] for i in items[2:]}
    for m in review:
        now = index.get(m["id"])
        assert now["category"] == "Travel/Beaches" and not now["reviewed"]
        assert (lib / "Travel" / "Beaches") in __import__("pathlib").Path(now["dest"]).parents
    assert refile_unchecked(lib, index, Colours("Travel/Beaches"), SortOptions()) == []
    for m in review:
        undo_review(lib, index, m["id"], m["category"], m["reviewed"], m["corrected_from"])
    assert {i["category"] for i in index.list_images()} == {"Nature/Water"}


def test_sorting_again_leaves_doubtful_and_private_moves_alone(lib):
    index = Index(lib)
    assert refile_unchecked(lib, index, Colours("Travel/Beaches", 0.3), SortOptions()) == []
    assert refile_unchecked(lib, index, Colours("Documents/Letters"), SortOptions()) == []
    index.db.execute("UPDATE images SET embed_model='older'")
    assert refile_unchecked(lib, index, Colours("Travel/Beaches"), SortOptions()) == []


def test_ready_made_fingerprints_match_the_folder_list():
    """Changed a description? Run packaging/make_phrases.py."""
    every = {**idea_folders(), **DEFAULT_CATEGORIES}
    assert {d for ds in every.values() for d in ds} <= set(known_phrases())
    centre, shifts = known_tuning()
    assert centre.shape == (768,) and set(shifts) <= set(every)
    assert all(np.isfinite(s).all() for s in shifts.values())
    assert EMBED_MODEL


def test_stand_in_models_are_not_tuned():
    class Fake:
        def embed_text(self, texts):
            return np.ones((len(texts), 768), dtype=np.float32) / 768 ** .5

    c = Classifier(DEFAULT_CATEGORIES, model=Fake())
    s = c.folder_similarities(np.ones((1, 768), dtype=np.float32) / 768 ** .5)
    assert np.allclose(s, 1, atol=1e-4)
