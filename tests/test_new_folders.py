"""Subfolders, folders LocalSort creates for photos that fit none, and your own folders."""

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from localsort.discover import CROSS_MAIN_BELOW, Discoverer, can_discover, idea_folders
from localsort.model import Classifier, Prediction
from localsort.organizer import Index, SortOptions, safe_category_name, sort_images

# Words the stand-in model "understands", one direction each.
WORDS = ["beach", "snow", "forest", "receipt", "guitar"]
COLOURS = {  # what each test photo shows
    (250, 250, 250): {"snow": 1.0, "forest": 0.35},
    (20, 120, 40): {"forest": 1.0},
    (240, 220, 160): {"beach": 1.0},
}


def _vec(weights: dict[str, float]) -> np.ndarray:
    v = np.zeros(len(WORDS) + 1, dtype=np.float32)
    for w, x in weights.items():
        v[WORDS.index(w)] = x
    if not v.any():
        v[-1] = 1.0  # anything else: unrelated to every test photo
    return v / np.linalg.norm(v)


class WordModel:
    """Stand-in for the image model: text points at the words it contains."""

    def embed_text(self, texts):
        return np.stack([_vec({w: 1.0 for w in WORDS if w in t.lower()}) for t in texts])

    def embed_images(self, images):
        return np.stack([_vec(COLOURS[im.convert("RGB").getpixel((0, 0))]) for im in images])


CATS = {"Travel/Beaches": ["a beach"], "Nature/Forests": ["a forest"],
        "Documents/Receipts": ["a receipt"]}


def _photo(folder: Path, name: str, colour) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / name
    Image.new("RGB", (64, 48), colour).save(p)
    return p


def test_safe_names_allow_one_subfolder():
    assert safe_category_name(" Travel / Road trips ") == "Travel/Road trips"
    assert safe_category_name("Garden") == "Garden"
    for bad in ("a/b/c", "../x", "Travel/", "/x", "_Review", "Travel/..", "C:"):
        with pytest.raises(ValueError):
            safe_category_name(bad)


def test_main_folder_view_includes_subfolders(tmp_path):
    clf = Classifier(CATS, model=WordModel())
    _photo(tmp_path / "in", "beach.png", (240, 220, 160))
    _photo(tmp_path / "in", "forest.png", (20, 120, 40))
    sort_images(tmp_path / "in", tmp_path / "lib", clf,
                SortOptions(ocr=False, new_folders=False))
    index = Index(tmp_path / "lib")
    assert [i["category"] for i in index.list_images("Travel")] == ["Travel/Beaches"]
    assert [i["category"] for i in index.list_images("Travel/Beaches")] == ["Travel/Beaches"]
    assert index.list_images("Trav") == []


def test_photo_that_fits_nothing_gets_a_new_folder_and_it_is_remembered(tmp_path):
    lib = tmp_path / "lib"
    _photo(tmp_path / "in", "snow1.png", (250, 250, 250))
    _photo(tmp_path / "in", "snow2.png", (250, 250, 250))
    _photo(tmp_path / "in", "beach.png", (240, 220, 160))
    clf = Classifier(CATS, model=WordModel())
    assert can_discover(clf)
    run = sort_images(tmp_path / "in", lib, clf, SortOptions(ocr=False))
    by_name = {r.source.name: r for r in run.results}
    assert by_name["snow1.png"].category == "Nature/Snow"
    assert by_name["snow1.png"].new_folder and by_name["snow2.png"].new_folder
    assert by_name["snow1.png"].dest.parent.parent == lib / "Nature" / "Snow"
    assert by_name["beach.png"].category == "Travel/Beaches"
    assert not by_name["beach.png"].new_folder
    index = Index(lib)
    assert index.folders() == {"Nature/Snow": idea_folders()["Nature/Snow"]}
    assert index.new_folders() == ["Nature/Snow"]

    # A later sort, with a fresh sorter, files snow straight into the folder.
    _photo(tmp_path / "in2", "snow3.png", (250, 250, 250))
    run = sort_images(tmp_path / "in2", lib, Classifier(CATS, model=WordModel()),
                      SortOptions(ocr=False))
    assert run.results[0].category == "Nature/Snow" and not run.results[0].new_folder


def test_no_new_folders_when_turned_off_or_in_a_dry_run(tmp_path):
    _photo(tmp_path / "in", "snow.png", (250, 250, 250))
    run = sort_images(tmp_path / "in", tmp_path / "lib", Classifier(CATS, model=WordModel()),
                      SortOptions(ocr=False, new_folders=False))
    assert run.results[0].category == "Nature/Forests"
    run = sort_images(tmp_path / "in", tmp_path / "lib2", Classifier(CATS, model=WordModel()),
                      SortOptions(ocr=False, dry_run=True))
    assert run.results[0].category == "Nature/Snow"  # the preview matches a real sort
    assert not (tmp_path / "lib2").exists()


def _pred(category, confidence, emb, best):
    return Prediction(category, confidence, {}, embedding=emb, best_similarity=best)


def test_discovery_safety_rules():
    clf = Classifier(CATS, model=WordModel())
    d = Discoverer(clf)
    guitar = _vec({"guitar": 1.0})  # fits "Musical instruments", a new main folder
    assert d.suggest(_pred("Nature/Forests", 0.4, guitar, 0.0)) == "Musical instruments"
    # Moving to another main folder only when the sorter is unsure.
    assert d.suggest(_pred("Nature/Forests", CROSS_MAIN_BELOW, guitar, 0.0)) is None
    # Never out of Documents or Screenshots.
    assert d.suggest(_pred("Documents/Receipts", 0.2, guitar, 0.0)) is None
    # Not when it's barely better than an existing folder.
    assert d.suggest(_pred("Nature/Forests", 0.4, guitar, 0.995)) is None
    # Your own corrections always win.
    p = _pred("Nature/Forests", 0.4, guitar, 0.0)
    p.learned = True
    assert d.suggest(p) is None


def test_existing_library_folders_are_not_ideas_again():
    clf = Classifier({**CATS, "Nature/Snow": ["snow"]}, model=WordModel())
    assert "Nature/Snow" not in Discoverer(clf).ideas.names
