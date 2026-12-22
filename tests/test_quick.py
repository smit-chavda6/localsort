"""Quick check: groups of look-alikes that can be confirmed together."""

import json
import threading
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from localsort import quick
from localsort.model import Prediction
from localsort.organizer import REVIEW_FOLDER, Index, SortOptions, sort_images
from localsort.review_server import ReviewApp, start_server

from test_review import req

H = {"X-LocalSort": "1"}
rng = np.random.default_rng(7)
SCENES = {s: rng.normal(size=64) for s in ("sea", "city", "cake", "fog")}


class ByName:
    """'Travel_Beaches-sea-1.png': filed in Travel/Beaches, looks like 'sea'."""

    def classify(self, images):
        out = []
        for im in images:
            cat, scene, n = Path(im.filename).stem.split("-")
            cat = cat.replace("_", "/")
            look = SCENES[scene] + np.random.default_rng(int(n)).normal(size=64) * 0.4
            sure = 0.3 if cat == "Unsure" else 0.9
            scores = ({"Nature/Fields": 0.3, "Food/Meals": 0.2, "Pets/Cats": 0.01} if cat == "Unsure"
                      else {cat: 0.9, "Food/Meals": 0.06, "Pets/Cats": 0.01})
            out.append(Prediction(max(scores, key=scores.get), sure, scores,
                                  embedding=look.astype(np.float32)))
        return out


@pytest.fixture
def library(tmp_path):
    def build(*names):
        src = tmp_path / "in"
        src.mkdir()
        for name in names:
            Image.fromarray(rng.integers(0, 255, (40, 40, 3), dtype=np.uint8)).save(src / f"{name}.png")
        dest = tmp_path / "out"
        sort_images(src, dest, ByName(), SortOptions(ocr=False))
        return dest
    return build


def names(group):
    return sorted(Path(i["dest"]).stem for i in group["items"])


def test_groups_share_a_folder_and_look_alike(library):
    dest = library(*[f"Travel_Beaches-sea-{n}" for n in range(4)],
                   *[f"Travel_Beaches-city-{n}" for n in range(10, 12)],  # same folder, other look
                   *[f"Nature_Water-sea-{n}" for n in range(20, 23)],  # same look, other folder
                   "Food_Desserts-cake-30")  # nothing like it: not in any group
    got = quick.find(Index(dest))
    assert [(g["category"], len(g["items"])) for g in got] == [
        ("Travel/Beaches", 4), ("Nature/Water", 3), ("Travel/Beaches", 2)]
    assert all("-sea-" in n for n in names(got[0])) and all("-city-" in n for n in names(got[2]))
    # Its own folder first, a plausible other, and no noise.
    assert [c["category"] for c in got[0]["choices"]] == ["Travel/Beaches", "Food/Meals"]


def test_group_size_is_limited_and_nobody_is_lost_or_repeated(library):
    dest = library(*[f"Travel_Beaches-sea-{n}" for n in range(30)])
    got = quick.find(Index(dest))
    ids = [i["id"] for g in got for i in g["items"]]
    assert max(len(g["items"]) for g in got) <= quick.MOST and len(ids) == len(set(ids)) == 30


def test_checked_skipped_and_trashed_photos_are_left_out(library):
    dest = library(*[f"Travel_Beaches-sea-{n}" for n in range(6)])
    app = ReviewApp(dest, [])
    ids = sorted(i["id"] for i in app.index.list_images())
    app.batch({"action": "file", "ids": ids[:1]})
    app.act(ids[1], "trash")
    got = app.quick(skip=ids[2:3])
    assert [i["id"] for i in sorted(got["groups"][0]["images"], key=lambda i: i["id"])] == ids[3:]
    assert app.quick(count_only=True) == {"total": 1, "photos": 4, "groups": []}


def test_unsure_photos_are_grouped_last_with_suggestions_only(library):
    dest = library(*[f"Unsure-fog-{n}" for n in range(5)], *[f"Travel_Cities-city-{n}" for n in range(10, 12)])
    got = quick.find(Index(dest))
    assert [g["category"] for g in got] == ["Travel/Cities", REVIEW_FOLDER]
    assert [c["category"] for c in got[1]["choices"]] == ["Nature/Fields", "Food/Meals"]
    app = ReviewApp(dest, [])
    ids = [i["id"] for i in got[1]["items"]]
    assert app.batch({"action": "file", "ids": ids, "category": "Nature/Fields"})["done"] == ids
    assert app.quick(count_only=True)["total"] == 1


def test_photo_whose_look_alikes_are_elsewhere_is_marked_and_first(library):
    dest = library(*[f"Travel_Beaches-sea-{n}" for n in range(12)],
                   *[f"Food_Desserts-cake-{n}" for n in range(20, 29)],
                   *[f"Food_Meals-sea-{n}" for n in range(40, 42)])  # look like beaches
    groups = quick.find(Index(dest))
    quick.mark_doubtful(Index(dest), groups)
    marked = {g["category"]: len(g["doubtful"]) for g in groups}
    assert marked["Travel/Beaches"] == 0 and marked["Food/Desserts"] == 0 and marked["Food/Meals"] >= 1
    meals = next(g for g in groups if g["category"] == "Food/Meals")
    assert meals["items"][0]["id"] in meals["doubtful"]


def test_empty_and_older_libraries(library, tmp_path):
    empty = ReviewApp(library(), [])
    assert empty.quick() == {"total": 0, "photos": 0, "groups": []}
    empty.index.db.execute("UPDATE images SET embedding=NULL")
    assert empty.quick()["groups"] == []


def test_over_http(library):
    dest = library(*[f"Travel_Beaches-sea-{n}" for n in range(4)])
    app = ReviewApp(dest, [])
    srv, _ = start_server(app)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port, url = srv.server_address[1], f"/{app.token}/api/quick"
    try:
        assert json.loads(req(port, "GET", url)[2])["photos"] == 4
        r = json.loads(req(port, "POST", url, {"skip": []}, H)[2])
        assert len(r["groups"][0]["images"]) == 4 and r["groups"][0]["doubtful"] == []
        assert req(port, "POST", url, {"skip": ["1"]}, H)[0] == 400
        assert req(port, "POST", url, {"skip": []})[0] == 403
    finally:
        srv.shutdown()
        srv.server_close()
