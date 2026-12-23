"""Made with AI? What files say, the careful wording, and the library check. (The
detector itself is a stand-in here; how well it does was measured separately.)"""

import json
import threading
import urllib.error
import urllib.request

import numpy as np
import pytest
from PIL import Image, PngImagePlugin

from localsort import aidetect, aimarks
from localsort.aidetect import CROP, crops, scan, verdict
from localsort.organizer import Index, SortOptions, lock_image, sort_images
from localsort.review_server import ReviewApp, start_server

from test_places import OneFolder

IPTC = b"http://cv.iptc.org/newscodes/digitalsourcetype/"


def png(path, **notes):
    info = PngImagePlugin.PngInfo()
    for k, v in notes.items():
        info.add_text(k, v)
    Image.new("RGB", (300, 260), (9, 99, 199)).save(path, pnginfo=info)
    return path


def with_bytes(path, extra):
    Image.new("RGB", (300, 260), (9, 99, 199)).save(path)
    path.write_bytes(path.read_bytes() + extra)
    return path


@pytest.mark.parametrize("notes, by", [
    ({"parameters": "a cat\nNegative prompt: dog\nSteps: 20, Sampler: Euler a, CFG scale: 7, Seed: 1"}, ""),
    ({"prompt": '{"3": {"class_type": "KSampler"}}'}, "ComfyUI"),
    ({"workflow": "{}"}, "ComfyUI"),
    ({"invokeai_metadata": "{}"}, "InvokeAI"),
    ({"Software": "NovelAI"}, "NovelAI"),
])
def test_generators_notes_are_recognised(tmp_path, notes, by):
    path = png(tmp_path / "a.png", **notes)
    assert aimarks.read(path) == {"kind": "made", "by": by}
    assert aimarks.read(path.read_bytes()) == {"kind": "made", "by": by}


def test_settings_in_a_jpegs_comment(tmp_path):
    im = Image.new("RGB", (300, 260))
    exif = im.getexif()
    exif.get_ifd(0x8769)[0x9286] = b"UNICODE\0" + "a cat\nSteps: 20, Sampler: Euler, Seed: 4".encode("utf-16-be")
    im.save(tmp_path / "a.jpg", exif=exif)
    assert aimarks.read(tmp_path / "a.jpg")["kind"] == "made"


def test_content_credentials(tmp_path):
    made, both = IPTC + b"trainedAlgorithmicMedia", IPTC + b"compositeWithTrainedAlgorithmicMedia"
    assert aimarks.read(with_bytes(tmp_path / "a.jpg", made)) == {"kind": "made", "by": ""}
    assert aimarks.read(with_bytes(tmp_path / "b.jpg", both)) == {"kind": "edited", "by": ""}
    assert aimarks.read(with_bytes(tmp_path / "c.jpg", made + b" " + both))["kind"] == "edited"  # the weaker claim


def test_ordinary_photos_have_no_mark(tmp_path):
    assert aimarks.read(with_bytes(tmp_path / "a.jpg", IPTC + b"digitalCapture")) is None
    assert aimarks.read(png(tmp_path / "b.png", Software="GIMP", Comment="Steps to the beach, prompt answer")) is None
    im = Image.new("RGB", (300, 260))
    exif = im.getexif()
    exif[0x010F], exif[0x0131] = "Canon", "Adobe Photoshop 25.0"
    im.save(tmp_path / "c.jpg", exif=exif)
    assert aimarks.read(tmp_path / "c.jpg") is None
    (tmp_path / "d.jpg").write_bytes(b"")
    assert aimarks.read(tmp_path / "d.jpg") is None


@pytest.mark.parametrize("size, n", [((4000, 3000), 3), ((3000, 4000), 3), ((300, 260), 3), ((900, 900), 3),
                                     ((528, 528), 1), ((5000, 210), 3)])
def test_the_detector_gets_full_squares(size, n):
    c = crops(Image.new("RGB", size, (255, 0, 0)))
    assert c.shape == (n, 3, CROP, CROP) and c.dtype == np.float32
    assert (c[:, 0] == 1).all() and (c[:, 1:] == 0).all()


def test_wording_follows_the_evidence():
    assert verdict(0.01, {"kind": "made", "by": ""}) == "made"  # the file's word beats the guess
    assert [verdict(s, None) for s in (0.99, aidetect.LIKELY, aidetect.MAYBE, 0.01, None)] == [
        "likely", "likely", "maybe", "unlikely", "small"]


class Looks:
    """Says AI for red pictures."""
    asked = 0

    def score(self, img):
        self.asked += 1
        return 0.97 if img.convert("RGB").getpixel((0, 0))[0] > 200 else 0.02


@pytest.fixture
def library(tmp_path):
    src = tmp_path / "in"
    src.mkdir()
    Image.new("RGB", (300, 260), (250, 0, 0)).save(src / "red.png")
    Image.new("RGB", (300, 260), (0, 0, 250)).save(src / "blue.png")
    Image.new("RGB", (90, 60), (250, 0, 0)).save(src / "tiny.png")
    png(src / "says.png", workflow="{}")
    sort_images(src, tmp_path / "lib", OneFolder(), SortOptions(ocr=False))
    return tmp_path / "lib"


def test_library_check_can_stop_and_go_on(library):
    index, looks = Index(library), Looks()
    first = scan(index, looks, should_stop=lambda: looks.asked >= 1)
    assert first["stopped"] and 0 < first["scanned"] < 4
    rest = scan(index, looks)
    assert first["scanned"] + rest["scanned"] == 4 and first["found"] + rest["found"] == 2
    assert scan(index, looks) == {"scanned": 0, "found": 0, "stopped": False}
    found = ReviewApp(library, []).ai_photos()
    assert (found["checked"], found["left"]) == (4, 0)
    assert [(p["name"], p["ai"]["verdict"]) for p in found["images"]] == [("says.png", "made"), ("red.png", "likely")]
    assert {i["category"] for i in index.list_images()} == {"Travel/Cities"}  # nothing was moved


def test_a_better_detector_asks_again(library, monkeypatch):
    index = Index(library)
    scan(index, Looks())
    monkeypatch.setattr(aidetect, "AI_MODEL_TAG", "newer")
    assert len(aidetect.unchecked(index)) == 4
    assert ReviewApp(library, []).images("all", None)[0]["ai"] is None


def test_locking_a_photo_forgets_the_answer(library):
    from localsort.vault import Vault

    index = Index(library)
    scan(index, Looks())
    vault = Vault(library)
    vault.create("a long enough passphrase")
    lock_image(library, index, 1, vault)
    aidetect.store(index, 1, 0.9, None)  # a check that finishes late
    assert index.db.execute("SELECT ai_score, ai_mark, ai_model FROM images WHERE id=1").fetchone() == (None,) * 3
    app = ReviewApp(library, [])
    with pytest.raises(FileNotFoundError):
        app.ai_check(1)


@pytest.fixture
def server(library, monkeypatch):
    monkeypatch.setattr(aidetect, "shared", Looks)
    srv, url = start_server(ReviewApp(library, []))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield url
    srv.shutdown()
    srv.server_close()


def post(url, data, **headers):
    r = urllib.request.Request(url, data, {"X-LocalSort": "1", **headers})
    try:
        with urllib.request.urlopen(r, timeout=10) as got:
            return got.status, json.loads(got.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_checking_one_picture_from_anywhere(server, library, tmp_path):
    before = sorted(p.name for p in library.rglob("*"))
    code, got = post(server + "api/ai/check", (tmp_path / "in" / "red.png").read_bytes())
    assert code == 200 and got == {"verdict": "likely", "score": 0.97, "by": ""}
    assert post(server + "api/ai/check", (tmp_path / "in" / "says.png").read_bytes())[1]["by"] == "ComfyUI"
    assert post(server + "api/ai/check", b"not a picture")[0] == 400
    assert sorted(p.name for p in library.rglob("*")) == before  # not kept
    assert post(server + "api/ai/check", b"x", **{"X-LocalSort": "0"})[0] == 403  # other websites can't ask
    assert post(server + "api/ai/check", b"x", Origin="https://example.com")[0] == 403


def test_checking_a_library_photo(server):
    code, got = post(server + "api/images/1/ai", b"{}")
    assert code == 200 and got["image"]["ai"]["verdict"] in ("made", "likely", "small", "unlikely")
    assert post(server + "api/images/999/ai", b"{}")[0] == 400
