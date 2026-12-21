import http.client
import json
import threading

import numpy as np
import pytest
from PIL import Image

from localsort.model import Prediction
from localsort.organizer import (
    REVIEW_FOLDER, Index, SortOptions, review_image, sort_images, undo_last,
)
from localsort.review_server import ReviewApp, start_server

from test_localsort import FakeClassifier, make


class ColorEmbeddingClassifier:
    """Always guesses People (wrongly), but gives each image a color fingerprint."""

    def classify(self, images):
        out = []
        for im in images:
            v = np.array(im.convert("RGB").resize((1, 1)).getpixel((0, 0)), dtype=np.float32) + 1
            out.append(Prediction("People", 0.6, {"People": 0.6, "Food": 0.3}, embedding=v))
        return out


@pytest.fixture
def sorted_dest(tmp_path):
    src = tmp_path / "inbox"
    make(src / "pizza.jpg", (255, 0, 0), "2023:07:14 12:00:00")
    make(src / "blurry.jpg", (128, 128, 128), "2022:01:01 00:00:00")
    dest = tmp_path / "sorted"
    sort_images(src, dest, FakeClassifier(), SortOptions())
    return dest


def ids(dest):
    idx = Index(dest)
    return {r["dest"].rsplit("/", 1)[1]: r["id"] for r in idx.list_images()}, idx


def test_move_to_other_category_keeps_year_and_marks_reviewed(sorted_dest):
    by_name, idx = ids(sorted_dest)
    item = review_image(sorted_dest, idx, by_name["pizza.jpg"], "Travel")
    assert (sorted_dest / "Travel" / "2023" / "pizza.jpg").is_file()
    assert not (sorted_dest / "Food").exists()  # empty folders cleaned up
    assert item["reviewed"] and item["corrected_from"] == "Food" and item["category"] == "Travel"
    # Moving again keeps the original guess as corrected_from.
    item = review_image(sorted_dest, idx, by_name["pizza.jpg"], "People")
    assert item["corrected_from"] == "Food"


def test_confirm_keeps_file_and_review_folder_needs_a_real_category(sorted_dest):
    by_name, idx = ids(sorted_dest)
    item = review_image(sorted_dest, idx, by_name["pizza.jpg"])
    assert item["reviewed"] and item["corrected_from"] is None
    assert (sorted_dest / "Food" / "2023" / "pizza.jpg").is_file()
    with pytest.raises(ValueError):
        review_image(sorted_dest, idx, by_name["pizza.jpg"], REVIEW_FOLDER)
    with pytest.raises(ValueError):
        review_image(sorted_dest, idx, by_name["pizza.jpg"], "../..")
    item = review_image(sorted_dest, idx, by_name["blurry.jpg"], "Nature")
    assert (sorted_dest / "Nature" / "2022" / "blurry.jpg").is_file()


def test_undo_still_works_after_a_review_move(tmp_path):
    src = tmp_path / "inbox"
    make(src / "pizza.jpg", (255, 0, 0))
    dest = tmp_path / "sorted"
    sort_images(src, dest, FakeClassifier(), SortOptions(move=True))
    by_name, idx = ids(dest)
    review_image(dest, idx, by_name["pizza.jpg"], "Travel")
    assert undo_last(dest) == (1, 0)
    assert (src / "pizza.jpg").is_file()


def test_sorter_learns_from_corrections(tmp_path):
    dest = tmp_path / "sorted"
    import numpy as np
    from PIL import ImageEnhance

    rng = np.random.default_rng(3)
    base = Image.fromarray(np.clip(np.array([250, 10, 10]) + rng.normal(0, 30, (60, 80, 3)), 0, 255)
                           .astype(np.uint8))
    (tmp_path / "a").mkdir()
    base.save(tmp_path / "a" / "red1.png")
    sort_images(tmp_path / "a", dest, ColorEmbeddingClassifier(), SortOptions())
    by_name, idx = ids(dest)
    review_image(dest, idx, by_name["red1.png"], "Food")  # you correct People -> Food

    (tmp_path / "b").mkdir()
    # The same photo, slightly brighter and smaller (an edited copy).
    ImageEnhance.Brightness(base.resize((40, 30))).enhance(1.08).save(tmp_path / "b" / "red2.png")
    make(tmp_path / "b" / "blue.png", (10, 10, 250))  # a different one
    run = sort_images(tmp_path / "b", dest, ColorEmbeddingClassifier(), SortOptions())
    got = {r.source.name: (r.category, r.learned) for r in run.results}
    assert got["red2.png"] == ("Food", True)
    assert got["blue.png"] == ("People", False)


def test_old_index_is_upgraded(tmp_path):
    import sqlite3

    d = tmp_path / "dest" / ".localsort"
    d.mkdir(parents=True)
    db = sqlite3.connect(d / "index.sqlite")
    db.execute("CREATE TABLE images (id INTEGER PRIMARY KEY, run_id TEXT, source TEXT,"
               " dest TEXT UNIQUE, sha256 TEXT, category TEXT, confidence REAL, scores TEXT,"
               " taken TEXT, sensitive INTEGER, action TEXT, created REAL)")
    db.commit()
    db.close()
    idx = Index(tmp_path / "dest")
    cols = {r[1] for r in idx.db.execute("PRAGMA table_info(images)")}
    assert {"reviewed", "corrected_from", "embedding", "learned"} <= cols


# ------------------------------------------------------------------ server
@pytest.fixture
def server(sorted_dest):
    app = ReviewApp(sorted_dest, ["People", "Food", "Nature", "Travel"])
    srv, url = start_server(app)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield app, srv.server_address[1], app.token
    srv.shutdown()
    srv.server_close()


def req(port, method, path, body=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    c.request(method, path, body=json.dumps(body) if body is not None else None,
              headers=headers or {})
    r = c.getresponse()
    data = r.read()
    hdrs = dict(r.getheaders())
    c.close()
    return r.status, hdrs, data


def test_server_listens_on_loopback_only(server):
    app, port, token = server
    # start_server binds 127.0.0.1, never 0.0.0.0
    status, _, _ = req(port, "GET", f"/{token}/api/summary")
    assert status == 200


def test_server_requires_secret_token_and_local_host(server):
    app, port, token = server
    assert req(port, "GET", "/api/summary")[0] == 404
    assert req(port, "GET", "/wrong-token/api/summary")[0] == 404
    assert req(port, "GET", f"/{token}/api/summary", headers={"Host": "evil.example:80"})[0] == 421
    assert req(port, "GET", f"/{token}/thumb/../../etc/passwd")[0] == 404


def test_page_has_strict_security_headers(server):
    app, port, token = server
    status, h, body = req(port, "GET", f"/{token}/")
    assert status == 200 and b"LocalSort" in body
    assert "default-src 'none'" in h["Content-Security-Policy"]
    assert h["Referrer-Policy"] == "no-referrer"
    assert h["Cache-Control"] == "no-store"
    import re

    assets = re.findall(rb'(?:src|href)="\./((?:assets|fonts)/[^"]+)"', body)
    assert any(a.endswith(b".js") for a in assets) and any(a.endswith(b".css") for a in assets)
    for a in assets:
        status, h, data = req(port, "GET", f"/{token}/{a.decode()}")
        assert status == 200 and data, a
    assert "font-src 'self'" in h.get("Content-Security-Policy", "")
    # Only real files of known types inside the app's web folder are served.
    for bad in ("assets/../../review_server.py", "assets/nope.js", "assets/x.py", "fonts/",
                "..%2Fmodel.py", "index.html/../x"):
        assert req(port, "GET", f"/{token}/{bad}")[0] == 404, bad


def test_changes_require_custom_header_and_same_origin(server):
    app, port, token = server
    items = json.loads(req(port, "GET", f"/{token}/api/images?view=all")[2])["images"]
    pizza = next(i for i in items if i["name"] == "pizza.jpg")
    path = f"/{token}/api/images/{pizza['id']}"
    assert req(port, "POST", path, {"category": "Travel"})[0] == 403  # no header
    bad = {"X-LocalSort": "1", "Origin": "https://evil.example"}
    assert req(port, "POST", path, {"category": "Travel"}, bad)[0] == 403
    ok = {"X-LocalSort": "1", "Origin": f"http://127.0.0.1:{port}"}
    status, _, data = req(port, "POST", path, {"category": "Travel"}, ok)
    assert status == 200
    res = json.loads(data)
    assert res["image"]["category"] == "Travel" and res["image"]["reviewed"]
    assert res["summary"]["unreviewed"] == 1


def test_api_lists_unsure_first_and_serves_thumbnails(server):
    app, port, token = server
    items = json.loads(req(port, "GET", f"/{token}/api/images?view=todo")[2])["images"]
    assert items[0]["category"] == REVIEW_FOLDER  # least confident first
    status, h, data = req(port, "GET", f"/{token}/thumb/{items[0]['id']}")
    assert status == 200 and h["Content-Type"] == "image/jpeg" and data[:2] == b"\xff\xd8"
    assert req(port, "GET", f"/{token}/thumb/99999")[0] == 404
    status, _, data = req(port, "POST", f"/{token}/api/images/{items[0]['id']}",
                          {"category": "../x"}, {"X-LocalSort": "1"})
    assert status == 400


def test_folder_you_make_is_kept_for_later_sorts(sorted_dest):
    by_name, idx = ids(sorted_dest)
    app = ReviewApp(sorted_dest, ["People", "Food", "Nature", "Travel"])
    app.review(by_name["pizza.jpg"], "Food/Pizza nights")
    assert (sorted_dest / "Food" / "Pizza nights" / "2023" / "pizza.jpg").is_file()
    assert Index(sorted_dest).folders() == {"Food/Pizza nights": ["pizza nights"]}
    assert Index(sorted_dest).new_folders() == []  # yours, not LocalSort's
    summary = app.summary()
    assert "Food/Pizza nights" in summary["categories"] and summary["new_folders"] == []
