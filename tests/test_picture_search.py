import json
import threading
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from localsort.model import Prediction, default_model_dir
from localsort.organizer import Index, SortOptions, sort_images, trash_image
from localsort.picture_search import RELATIVE, STRONG, WEAK, PictureSearch
from localsort.review_server import ReviewApp, start_server

from test_review import req

# A tiny 4-dimensional "model": generic, cat, car, sea.
AXES = {"cat": 1, "car": 2, "sea": 3}


def unit(v):
    v = np.asarray(v, dtype=np.float32)
    return v / np.linalg.norm(v)


class FakeClip:
    def __init__(self):
        self.calls = 0

    def text(self, texts):
        self.calls += 1
        out = []
        for t in texts:
            v = np.zeros(4, np.float32)
            v[0] = 1.0  # every phrase is a bit "generic"
            for word, axis in AXES.items():
                if word in t:
                    v[axis] = 1.0
            out.append(unit(v))
        return np.stack(out)


class VectorClassifier:
    """Gives each image a fingerprint based on its file name."""

    VECTORS = {
        "p1.png": [1, 1, 0, 0],
        "p2.png": [1, 0, 1, 0],
        "p3.png": [1, 0.6, 0, 0],  # a car with a cat in a corner: weak cat match
        "p4.png": [1, 0, 0, 1],
        "receipt.png": [1, 0, 0, 0],  # mentions 'cat' only in its text
    }

    def classify(self, images):
        return [Prediction("People", 0.9, {"People": 0.9},
                           embedding=unit(self.VECTORS[Path(im.filename).name]))
                for im in images]


@pytest.fixture
def library(tmp_path):
    src = tmp_path / "inbox"
    src.mkdir()
    for i, name in enumerate(VectorClassifier.VECTORS):
        Image.new("RGB", (32, 32), (i * 40, 10, 10)).save(src / name)
    dest = tmp_path / "sorted"
    sort_images(src, dest, VectorClassifier(), SortOptions(ocr=False))
    index = Index(dest)
    ids = {Path(r["dest"]).name: r["id"] for r in index.list_images()}
    index.set_text(ids["receipt.png"], "PET SHOP\ncat food 4.99")
    index.commit()
    return dest, index, ids


def names(index, pairs):
    return [Path(index.get(i)["dest"]).name for i, _ in pairs]


def test_finds_photos_by_what_they_show(library):
    dest, index, ids = library
    ps = PictureSearch(FakeClip())
    matches, maybe = ps.search(index, "cat")
    assert names(index, matches) == ["p1.png"]
    assert names(index, maybe) == ["p3.png"]  # weaker, shown separately
    bar = max(STRONG, RELATIVE * matches[0][1])
    assert all(s >= bar for _, s in matches) and all(WEAK <= s < bar for _, s in maybe)
    assert names(index, ps.search(index, "red car")[0])[0] == "p2.png"
    assert ps.search(index, "zebra") == ([], [])  # unrelated words: nothing
    assert ps.search(index, "   ") == ([], [])


def test_query_and_baseline_are_cached(library):
    dest, index, ids = library
    clip = FakeClip()
    ps = PictureSearch(clip)
    ps.search(index, "cat")
    calls = clip.calls
    ps.search(index, "Cat")  # same words, different case
    assert clip.calls == calls


def test_trashed_photos_disappear_after_invalidate(library):
    dest, index, ids = library
    ps = PictureSearch(FakeClip())
    assert names(index, ps.search(index, "sea")[0]) == ["p4.png"]
    trash_image(dest, index, ids["p4.png"])
    ps.invalidate()
    assert ps.search(index, "sea")[0] == []


def test_server_combines_text_and_picture_results_without_repeats(library):
    dest, index, ids = library
    app = ReviewApp(dest, ["People"], clip=FakeClip())
    srv, _ = start_server(app)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        port, token = srv.server_address[1], app.token
        res = json.loads(req(port, "GET", f"/{token}/api/search?q=cat")[2])
        assert [i["name"] for i in res["text"]] == ["receipt.png"]
        assert [i["name"] for i in res["pictures"]] == ["p1.png"]
        assert [i["name"] for i in res["maybe"]] == ["p3.png"]
        assert res["picture_search"] is True
        assert {i["why"] for i in res["pictures"]} == {"looks"}
        # Trashing via the server refreshes picture results.
        h = {"X-LocalSort": "1"}
        assert req(port, "POST", f"/{token}/api/images/{ids['p1.png']}/trash", {}, h)[0] == 200
        res = json.loads(req(port, "GET", f"/{token}/api/search?q=cat")[2])
        assert "p1.png" not in [i["name"] for i in res["pictures"] + res["maybe"]]
    finally:
        srv.shutdown()
        srv.server_close()


# ------------------------------------------------------------------ real model
skimage_data = pytest.importorskip("skimage").__file__
needs_model = pytest.mark.skipif(
    not (default_model_dir() / "tokenizer.json").is_file(), reason="model not downloaded"
)


@needs_model
def test_real_model_picture_search(tmp_path):
    from localsort import privacy
    from localsort.categories import DEFAULT_CATEGORIES
    from localsort.model import ClipClassifier, LazyClip

    data = Path(skimage_data).parent / "data"
    src = tmp_path / "inbox"
    src.mkdir()
    for name in ("chelsea.png", "coffee.png", "astronaut.png", "grass.png"):
        (src / name).write_bytes((data / name).read_bytes())
    dest = tmp_path / "sorted"
    privacy.enable_offline_mode()
    try:
        sort_images(src, dest, ClipClassifier(DEFAULT_CATEGORIES), SortOptions(ocr=False))
        index = Index(dest)
        ps = PictureSearch(LazyClip.create())
        assert names(index, ps.search(index, "cat")[0]) == ["chelsea.png"]
        assert names(index, ps.search(index, "a cup of coffee")[0]) == ["coffee.png"]
        assert names(index, ps.search(index, "orange spacesuit")[0]) == ["astronaut.png"]
        assert ps.search(index, "red sports car") == ([], [])
    finally:
        privacy.disable_offline_mode()
