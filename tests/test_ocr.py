import json
import threading
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from localsort import privacy
from localsort.model import Prediction
from localsort.ocr import available, get_reader, normalize, snippet
from localsort.organizer import Index, SortOptions, review_image, sort_images, trash_image
from localsort.review_server import ReviewApp, start_server

from test_review import req

needs_ocr = pytest.mark.skipif(not available(), reason="rapidocr-onnxruntime not installed")


def text_image(lines, size=(900, 420)):
    im = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(im)
    font = ImageFont.load_default(size=44)
    for i, line in enumerate(lines):
        d.text((40, 40 + i * 80), line, fill="black", font=font)
    return im


class ByNameClassifier:
    """'doc*' files are Documents, everything else People."""

    def __init__(self):
        self.names = []

    def classify(self, images):
        return [
            Prediction("Documents" if Path(im.filename).name.startswith("doc") else "People",
                       0.9, {})
            for im in images
        ]


# ------------------------------------------------------------------ text helpers
def test_normalize_ignores_case_accents_punctuation_and_spaces():
    assert normalize("Grocery Mart! Café – 9:41…") == "grocerymartcafe941"
    assert normalize("東京 Straße") == "東京straße"


def test_snippet_finds_match_even_when_ocr_dropped_spaces():
    text = "GROCERYMART\nMilk 2.49\nTOTAL 16.90"
    s = snippet(text, [normalize("grocery mart")])
    assert s == {"before": "", "match": "GROCERYMART", "after": " Milk 2.49 TOTAL 16.90"}
    s = snippet(text, [normalize("16.90")])
    assert s["match"] == "16.90" and s["before"].endswith("TOTAL ")
    assert snippet(text, ["nothing"]) is None


# ------------------------------------------------------------------ index search
@pytest.fixture
def library(tmp_path):
    src = tmp_path / "inbox"
    src.mkdir()
    for name, color in [("doc_receipt.png", "white"), ("doc_letter.png", "ivory"),
                        ("holiday.png", "orange")]:
        Image.new("RGB", (64, 64), color).save(src / name)
    dest = tmp_path / "sorted"
    sort_images(src, dest, ByNameClassifier(), SortOptions(ocr=False))
    index = Index(dest)
    ids = {Path(r["dest"]).name: r["id"] for r in index.list_images()}
    index.set_text(ids["doc_receipt.png"], "GROCERYMART\nMilk 2.49\nTOTAL 16.90\nMilk")
    index.set_text(ids["doc_letter.png"], "Dear tenant,\nyour rent of 900 is due.\nGrocery list: milk")
    index.commit()
    return dest, index, ids


def test_search_matches_all_words_ignoring_spaces(library):
    dest, index, ids = library
    names = lambda q: [Path(r["dest"]).name for r, _ in index.search(q)]
    assert names("grocery mart") == ["doc_receipt.png"]  # 'GROCERYMART' despite the space
    assert set(names("grocery")) == {"doc_receipt.png", "doc_letter.png"}
    assert names("milk total") == ["doc_receipt.png"]  # every word must match
    assert names("milk")[0] == "doc_receipt.png"  # two mentions rank higher
    assert names("holiday") == ["holiday.png"]  # file names count too
    assert names("documents rent") == ["doc_letter.png"]  # and folder names
    assert names("!!!") == [] and names("zebra") == []


def test_trashed_photos_are_not_found(library):
    dest, index, ids = library
    trash_image(dest, index, ids["doc_receipt.png"])
    assert [Path(r["dest"]).name for r, _ in index.search("grocery")] == ["doc_letter.png"]


# ------------------------------------------------------------------ real OCR
@needs_ocr
def test_ocr_reads_text_with_network_blocked():
    privacy.enable_offline_mode()
    try:
        text = get_reader().read(text_image(["INVOICE 4821", "TOTAL 99.50"]))
    finally:
        privacy.disable_offline_mode()
    assert "4821" in text and "99.50" in text
    assert text.index("4821") < text.index("99.50")  # reading order kept
    assert get_reader().read(Image.new("RGB", (300, 300), "orange")) == ""


@needs_ocr
def test_sorting_reads_documents_and_makes_them_searchable(tmp_path):
    src = tmp_path / "inbox"
    src.mkdir()
    text_image(["INVOICE 4821", "TOTAL 99.50"]).save(src / "doc_invoice.png")
    text_image(["BIRTHDAY PARTY"]).save(src / "party.png")  # People: not read by default
    dest = tmp_path / "sorted"
    run = sort_images(src, dest, ByNameClassifier(), SortOptions())
    got = {r.source.name: r.text_chars for r in run.results}
    assert got["doc_invoice.png"] > 0 and got["party.png"] == 0
    index = Index(dest)
    assert [Path(r["dest"]).name for r, _ in index.search("invoice 4821")] == ["doc_invoice.png"]
    assert index.search("birthday") == []
    # --ocr-all reads every photo
    dest2 = tmp_path / "sorted2"
    sort_images(src, dest2, ByNameClassifier(), SortOptions(ocr_all=True))
    assert len(Index(dest2).search("birthday party")) == 1


# ------------------------------------------------------------------ server
@pytest.fixture
def server(library):
    dest, index, ids = library
    app = ReviewApp(dest, ["People", "Documents"])
    srv, _ = start_server(app)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield app, srv.server_address[1], app.token, ids
    srv.shutdown()
    srv.server_close()


def test_search_and_text_endpoints(server):
    app, port, token, ids = server
    status, _, data = req(port, "GET", f"/{token}/api/search?q=grocery%20mart")
    res = json.loads(data)
    assert status == 200 and [i["name"] for i in res["text"]] == ["doc_receipt.png"]
    assert res["text"][0]["snippet"]["match"] == "GROCERYMART"
    assert res["text"][0]["has_text"] is True and res["text"][0]["why"] == "text"
    assert res["picture_search"] is False and res["pictures"] == [] == res["maybe"]
    text = json.loads(req(port, "GET", f"/{token}/api/images/{ids['doc_receipt.png']}/text")[2])
    assert text["text"].startswith("GROCERYMART")
    assert req(port, "GET", f"/{token}/api/images/99999/text")[0] == 404
    assert req(port, "GET", f"/wrong/api/search?q=milk")[0] == 404  # still needs the secret link


@needs_ocr
def test_filing_a_photo_under_documents_reads_its_text(tmp_path):
    src = tmp_path / "inbox"
    src.mkdir()
    text_image(["PASSPORT 77812"]).save(src / "scan.png")
    dest = tmp_path / "sorted"
    sort_images(src, dest, ByNameClassifier(), SortOptions())  # People: not read
    index = Index(dest)
    image_id = index.list_images()[0]["id"]
    assert index.search("77812") == []
    app = ReviewApp(dest, ["People", "Documents"])
    app.review(image_id, "Documents")
    assert len(app.index.search("passport 77812")) == 1


class FoodGuessClassifier:
    """Like the real model on a receipt: Food first, Documents second."""

    def classify(self, images):
        return [Prediction("Food", 0.61, {"Food": 0.61, "Documents": 0.28, "Screenshots": 0.07})
                for _ in images]


@needs_ocr
def test_mostly_text_photo_is_filed_as_document(tmp_path):
    src = tmp_path / "inbox"
    src.mkdir()
    text_image(["FRESH MARKET", "Bananas 1.20", "Coffee 9.40", "TOTAL 16.45"],
               size=(900, 400)).save(src / "receipt.png")
    Image.new("RGB", (400, 300), "brown").save(src / "cake.png")  # no text
    text_image(["CAFE"], size=(400, 200)).save(src / "sign.png")  # a little text
    dest = tmp_path / "sorted"
    run = sort_images(src, dest, FoodGuessClassifier(), SortOptions())
    got = {r.source.name: (r.category, r.filed_by_text) for r in run.results}
    assert got["receipt.png"] == ("Documents", True)
    assert got["cake.png"] == ("Food", False)
    assert got["sign.png"] == ("Food", False)  # one word isn't a document
    assert len(Index(dest).search("fresh market")) == 1
    # A dry run previews the same decision without changing anything.
    preview = sort_images(src, tmp_path / "preview", FoodGuessClassifier(), SortOptions(dry_run=True))
    assert {r.source.name: r.category for r in preview.results}["receipt.png"] == "Documents"
    assert not (tmp_path / "preview").exists()


def test_filler_words_are_ignored_in_text_search(library):
    dest, index, ids = library
    names = lambda q: [Path(r["dest"]).name for r, _ in index.search(q)]
    assert names("the rent") == ["doc_letter.png"]  # 'the' would match everything
    assert names("a zebra") == []  # not "everything containing an a"


class PortraitLooksLikeIDClassifier:
    """Like the real model on close-up portraits: Documents first, People second."""

    def __init__(self, top="Documents"):
        self.top = top

    def classify(self, images):
        scores = {self.top: 0.44, "People": 0.34, "Nature": 0.11, "Food": 0.11}
        return [Prediction(self.top, 0.44, dict(scores)) for _ in images]


def portrait(path):
    """A text-free picture (a stand-in for a head-and-shoulders photo)."""
    im = Image.new("RGB", (300, 300), (90, 70, 60))
    ImageDraw.Draw(im).ellipse((90, 60, 210, 200), fill=(220, 180, 150))
    im.save(path)


@needs_ocr
def test_text_free_photo_is_not_filed_as_a_document(tmp_path):
    src = tmp_path / "inbox"
    src.mkdir()
    portrait(src / "portrait.png")
    text_image(["PASSPORT", "SURNAME OKAFOR", "GIVEN NAMES BEN", "No 501234987"],
               size=(900, 400)).save(src / "passport.png")
    dest = tmp_path / "sorted"
    run = sort_images(src, dest, PortraitLooksLikeIDClassifier(), SortOptions())
    got = {r.source.name: (r.category, r.no_text, round(r.confidence, 2)) for r in run.results}
    assert got["portrait.png"] == ("People", True, round(0.34 / 0.56, 2))
    assert got["passport.png"][:2] == ("Documents", False)  # real document keeps its place
    row = next(r for r in Index(dest).list_images() if r["category"] == "People")
    assert row["no_text"] is True


@needs_ocr
def test_text_free_screenshot_guess_and_lock_sensitive(tmp_path):
    from localsort.vault import Vault

    src = tmp_path / "inbox"
    src.mkdir()
    portrait(src / "selfie.png")
    dest = tmp_path / "sorted"
    Vault(dest).create("velvet tractor ocean lamp", scrypt_n=2 ** 12)
    run = sort_images(src, dest, PortraitLooksLikeIDClassifier("Screenshots"),
                      SortOptions(lock_sensitive=True))
    (r,) = run.results
    assert (r.category, r.no_text, r.locked) == ("People", True, False)  # not locked by mistake


@needs_ocr
def test_your_corrections_win_over_the_text_check(tmp_path):
    class Learned(PortraitLooksLikeIDClassifier):
        def classify(self, images):
            preds = super().classify(images)
            for p in preds:
                p.learned = True
            return preds

    src = tmp_path / "inbox"
    src.mkdir()
    portrait(src / "id_photo_only.png")
    run = sort_images(src, tmp_path / "sorted", Learned(), SortOptions())
    assert run.results[0].category == "Documents"


@needs_ocr
def test_recheck_fixes_an_older_library(tmp_path):
    from localsort.organizer import recheck_text_categories, review_image

    src = tmp_path / "inbox"
    src.mkdir()
    portrait(src / "a.png")
    Image.open(src / "a.png").rotate(90).save(src / "b.png")  # another portrait
    text_image(["INVOICE 4821", "TOTAL 99.50", "Thank you", "VAT 20%"]).save(src / "inv.png")
    dest = tmp_path / "sorted"
    # Sorted the old way: no text reading, so the portraits sit in Documents.
    sort_images(src, dest, PortraitLooksLikeIDClassifier(), SortOptions(ocr=False))
    index = Index(dest)
    by = {Path(r["dest"]).name: r["id"] for r in index.list_images()}
    review_image(dest, index, by["b.png"])  # you confirmed b.png as a document
    reader = get_reader()

    preview = recheck_text_categories(dest, index, dry_run=True, reader=reader)
    assert [(Path(c["path"]).name, c["to"]) for c in preview] == [("a.png", "People")]
    assert next((dest / "Documents").rglob("a.png"))  # dry run moved nothing

    done = recheck_text_categories(dest, index, reader=reader)
    assert [(c["from"], c["to"]) for c in done] == [("Documents", "People")]
    assert next((dest / "People").rglob("a.png"))
    assert next((dest / "Documents").rglob("b.png"))  # reviewed: left alone
    assert next((dest / "Documents").rglob("inv.png"))  # has text: left alone
    assert recheck_text_categories(dest, index, reader=reader) == []  # nothing left to do
