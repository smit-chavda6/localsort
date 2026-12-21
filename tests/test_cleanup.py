import json
import threading
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageFilter

from localsort.duplicates import backfill, find_groups, reclaimable_bytes
from localsort.organizer import (
    TRASH_FOLDER, Index, SortOptions, empty_trash, mark_sharp, restore_image,
    review_image, sort_images, trash_image, undo_last,
)
from localsort.quality import DEFAULT_BLUR_THRESHOLD, sharpness
from localsort.review_server import ReviewApp, start_server

from test_review import ColorEmbeddingClassifier, req


def detailed(color, seed=0, size=(320, 240)):
    """A photo-like image: base color plus fine random texture (so it is sharp)."""
    rng = np.random.default_rng(seed)
    base = np.array(color, dtype=np.float32)
    noise = rng.normal(0, 40, (size[1], size[0], 1)).astype(np.float32)
    arr = np.clip(base + noise, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


@pytest.fixture
def library(tmp_path):
    src = tmp_path / "inbox"
    src.mkdir()
    detailed((250, 10, 10), 1).save(src / "red_a.png")
    # A real near-copy: the same picture, smaller and a little brighter.
    from PIL import ImageEnhance
    ImageEnhance.Brightness(detailed((250, 10, 10), 1).resize((160, 120))).enhance(1.1).save(
        src / "red_b_small.png")
    detailed((10, 10, 250), 3).save(src / "blue.png")
    detailed((10, 240, 10), 4).filter(ImageFilter.GaussianBlur(6)).save(src / "green_blurry.png")
    dest = tmp_path / "sorted"
    sort_images(src, dest, ColorEmbeddingClassifier(), SortOptions())
    return dest


def by_name(index):
    rows = index.list_images() + index.trashed()
    return {Path(r["dest"]).name: r for r in rows}


# ------------------------------------------------------------------ quality
def test_sharpness_separates_sharp_from_blurry():
    sharp = detailed((120, 120, 120), 7)
    assert sharpness(sharp) > 10 * DEFAULT_BLUR_THRESHOLD
    assert sharpness(sharp.filter(ImageFilter.GaussianBlur(4))) < DEFAULT_BLUR_THRESHOLD
    assert sharpness(Image.new("RGB", (4, 4))) == 0.0  # tiny images don't crash


def test_sort_records_quality(library):
    rows = by_name(Index(library))
    red = rows["red_a.png"]
    assert (red["width"], red["height"]) == (320, 240) and red["size"] > 0
    assert red["sharpness"] > DEFAULT_BLUR_THRESHOLD
    assert rows["green_blurry.png"]["sharpness"] < DEFAULT_BLUR_THRESHOLD
    assert [Path(r["dest"]).name for r in Index(library).blurry(DEFAULT_BLUR_THRESHOLD)] == [
        "green_blurry.png"
    ]


# ------------------------------------------------------------------ duplicates
def test_similar_shots_grouped_and_best_suggested(library):
    index = Index(library)
    groups = find_groups(index)
    assert len(groups) == 1
    g = groups[0]
    names = {Path(i["dest"]).name for i in g["items"]}
    assert names == {"red_a.png", "red_b_small.png"} and g["kind"] == "similar"
    assert by_name(index)["red_a.png"]["id"] == g["keep"]  # larger photo wins
    assert reclaimable_bytes(groups) == by_name(index)["red_b_small.png"]["size"]


def test_exact_copies_detected(library):
    index = Index(library)
    rows = by_name(index)
    # Simulate an exact copy of blue.png that got into the library some other way.
    copy = Path(rows["blue.png"]["dest"]).with_name("blue copy.png")
    copy.write_bytes(Path(rows["blue.png"]["dest"]).read_bytes())
    index.db.execute(
        "INSERT INTO images(run_id, source, dest, sha256, category, confidence, scores, taken,"
        " sensitive, action, created, size) SELECT run_id, source, ?, sha256, category,"
        " confidence, scores, taken, sensitive, action, created, size FROM images WHERE id=?",
        (str(copy), rows["blue.png"]["id"]),
    )
    index.commit()
    groups = find_groups(index)
    exact = [g for g in groups if g["kind"] == "exact"]
    assert len(exact) == 1 and groups[0] is exact[0]  # exact copies listed first
    assert {Path(i["dest"]).name for i in exact[0]["items"]} == {"blue.png", "blue copy.png"}


def test_not_duplicates_is_remembered(library):
    index = Index(library)
    ids = [i["id"] for i in find_groups(index)[0]["items"]]
    index.mark_not_duplicates(ids)
    assert find_groups(index) == []


# ------------------------------------------------------------------ trash
def test_trash_restore_round_trip(library):
    index = Index(library)
    item = by_name(index)["red_b_small.png"]
    original = Path(item["dest"])
    trashed = trash_image(library, index, item["id"])
    assert trashed["action"] == "trashed" and not original.exists()
    assert Path(trashed["dest"]).is_file()
    assert Path(trashed["dest"]).is_relative_to(library / TRASH_FOLDER)
    assert find_groups(index) == []  # trashed photos aren't duplicates any more
    with pytest.raises(ValueError):
        review_image(library, index, item["id"], "Food")
    restored = restore_image(library, index, item["id"])
    assert restored["action"] == "copied" and original.is_file()
    assert not (library / TRASH_FOLDER).exists()  # empty trash folders cleaned up


def test_empty_trash_deletes_only_trash(library):
    index = Index(library)
    rows = by_name(index)
    trash_image(library, index, rows["green_blurry.png"]["id"])
    assert empty_trash(library) == 1
    assert not (library / TRASH_FOLDER).exists()
    assert Path(rows["red_a.png"]["dest"]).is_file()
    assert Index(library).trashed() == []


def test_undo_skips_trashed_files(library):
    index = Index(library)
    trash_image(library, index, by_name(index)["blue.png"]["id"])
    restored, skipped = undo_last(library)
    assert restored == 3  # the other three copies are removed by undo
    assert (library / TRASH_FOLDER).exists()  # the trashed one is left alone


def test_keep_blurry_photo(library):
    index = Index(library)
    item = by_name(index)["green_blurry.png"]
    mark_sharp(index, item["id"])
    assert index.blurry(DEFAULT_BLUR_THRESHOLD) == []


def test_backfill_older_library(library):
    index = Index(library)
    index.db.execute("UPDATE images SET sharpness=NULL, width=NULL, height=NULL, size=NULL")
    index.commit()
    assert len(index.missing_quality(want_embeddings=False)) == 4
    done, failed = backfill(index)
    assert (done, failed) == (4, 0)
    assert index.missing_quality(want_embeddings=False) == []
    assert by_name(index)["red_a.png"]["width"] == 320


# ------------------------------------------------------------------ server
@pytest.fixture
def server(library):
    app = ReviewApp(library, ["People", "Food"])
    srv, _ = start_server(app)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield app, srv.server_address[1], app.token
    srv.shutdown()
    srv.server_close()


H = {"X-LocalSort": "1"}


def test_server_cleanup_flow(server, library):
    app, port, token = server
    summary = json.loads(req(port, "GET", f"/{token}/api/summary")[2])
    assert summary["duplicates"]["groups"] == 1 and summary["blurry"] == 1
    assert summary["trash"]["count"] == 0

    groups = json.loads(req(port, "GET", f"/{token}/api/duplicates")[2])["groups"]
    g = groups[0]
    extra = [i["id"] for i in g["images"] if i["id"] != g["keep"]]
    status, _, data = req(port, "POST", f"/{token}/api/duplicates/resolve",
                          {"keep": [g["keep"]], "remove": extra}, H)
    assert status == 200
    s = json.loads(data)["summary"]
    assert s["duplicates"]["groups"] == 0 and s["trash"]["count"] == 1

    trash = json.loads(req(port, "GET", f"/{token}/api/trash")[2])["images"]
    assert [t["id"] for t in trash] == extra and trash[0]["trashed"]
    assert req(port, "GET", f"/{token}/thumb/{extra[0]}")[0] == 200  # trash thumbnails work
    status, _, data = req(port, "POST", f"/{token}/api/images/{extra[0]}/restore", {}, H)
    assert status == 200 and json.loads(data)["summary"]["duplicates"]["groups"] == 1

    blurry = json.loads(req(port, "GET", f"/{token}/api/blurry")[2])["images"]
    assert len(blurry) == 1 and blurry[0]["blurry"]
    status, _, data = req(port, "POST", f"/{token}/api/images/{blurry[0]['id']}/sharp", {}, H)
    assert status == 200 and json.loads(data)["summary"]["blurry"] == 0


def test_server_cleanup_validation(server):
    app, port, token = server
    groups = json.loads(req(port, "GET", f"/{token}/api/duplicates")[2])["groups"]
    ids = [i["id"] for i in groups[0]["images"]]
    path = f"/{token}/api/duplicates/resolve"
    assert req(port, "POST", path, {"keep": [], "remove": ids}, H)[0] == 400
    assert req(port, "POST", path, {"keep": ids, "remove": ids}, H)[0] == 400
    assert req(port, "POST", path, {"keep": ["1"], "remove": []}, H)[0] == 400
    assert req(port, "POST", path, {"keep": [ids[0]], "remove": [ids[1]]})[0] == 403  # no header
    assert req(port, "POST", f"/{token}/api/images/{ids[0]}/explode", {}, H)[0] == 404
    assert req(port, "POST", f"/{token}/api/images/99999/trash", {}, H)[0] == 404
    # Keeping both: the group is dismissed and not shown again.
    assert req(port, "POST", path, {"keep": ids, "remove": []}, H)[0] == 200
    assert json.loads(req(port, "GET", f"/{token}/api/duplicates")[2])["groups"] == []
