"""Learning from old folders, search in Hindi and Gujarati, hiding details, dates and
places by hand, the photo book and the update check."""

import io
import json
import re
import subprocess
import sys

import numpy as np
import pytest
from PIL import Image, ImageDraw

from localsort import edit, photobook, taught, update, words
from localsort.model import EMBED_MODEL, Prediction
from localsort.organizer import Index, SortOptions, refile_unchecked, sort_images
from localsort.places import find_places
from localsort.review_server import ReviewApp


# --- a stand-in for the model: a photo's colour decides its fingerprint ----------
CENTRE, _ = taught._ordinary()
rng = np.random.default_rng(5)
KINDS = {c: rng.normal(size=768) for c in ("red", "green", "blue")}


def emb(kind, k=0):
    noise = np.random.default_rng(k).normal(size=768) * 0.5
    v = KINDS[kind] + noise
    return (CENTRE + v / np.linalg.norm(v) * 0.7).astype(np.float32)


class Fake:
    """Files everything under Nature/Water, whatever it is."""

    def classify(self, images):
        out = []
        for im in images:
            r, g, b = im.convert("RGB").getpixel((0, 0))
            kind = ("red", "green", "blue")[int(np.argmax([r, g, b]))]
            out.append(self.one(emb(kind, r * 7 + g * 3 + b)))
        return out

    def one(self, e):
        return Prediction("Nature/Water", 0.9, {"Nature/Water": 0.9}, embedding=e)

    def classify_embeddings(self, e):
        return [self.one(x) for x in e]


def photo(path, colour, size=(60, 40), n=0):
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", size, colour)
    d = ImageDraw.Draw(im)
    for i in range(6):  # different pictures of one colour
        d.point((10 + (n * 7 + i * 5) % 45, 10 + (n * 3 + i) % 25), (n * 31 % 255, 90, i * 40))
    im.save(path, quality=95)
    return path


@pytest.fixture
def old(tmp_path):
    for i in range(12):
        photo(tmp_path / "old" / "Boats" / "2019" / f"r{i}.jpg", (200 + i, 10, 10), n=i)
        photo(tmp_path / "old" / "Goa 2019" / f"m{i}.jpg", [(200, 9, i), (9, 200, i), (9, i, 200)][i % 3], n=i)
    photo(tmp_path / "old" / "One" / "x.jpg", (9, 9, 200))
    return tmp_path / "old"


# --- learning from folders you sorted --------------------------------------------
def test_dates_are_not_folders_and_events_are_not_learned(old):
    groups = taught.groups_in(old)
    assert {k: len(v) for k, v in groups.items()} == {"Boats": 12, "Goa 2019": 12, "One": 1}
    got = {f["name"]: f for f in taught.look(old, Fake(), ["Nature/Water"])["folders"]}
    assert got["Goa 2019"]["to"] is None and got["Goa 2019"]["why"] in ("mixed", "occasion")  # an event either way
    assert got["One"]["why"] == "few"
    # The sorter agrees with itself that these are Water: suggested, and yours to change.
    assert got["Boats"]["to"] == "Nature/Water" and got["Boats"]["why"] == "looks"


def test_a_folder_of_one_kind_keeps_its_name_when_the_sorter_has_none():
    groups = {"Kids": np.stack([emb("red", i) for i in range(10)])}
    out = taught.suggest(groups, {"Kids": ["A", "B", "C", "D", "E"] * 2}, ["Nature/Water"])
    assert out["Kids"]["to"] == "Kids" and out["Kids"]["why"] == "yours"
    out = taught.suggest({"नदी": groups["Kids"]}, {"नदी": ["A"] * 10}, ["Travel/River", "Pets/Dogs"])
    assert out["नदी"] == {**out["नदी"], "to": "Travel/River", "why": "name"}


def test_taught_folders_get_new_photos_and_leave_the_others(old, tmp_path):
    lib = tmp_path / "lib"
    index = Index(lib)
    index.commit()
    before = sorted(p.stat().st_mtime_ns for p in old.rglob("*.jpg"))
    got = taught.look(old, Fake(), [])
    assert taught.learn(index, str(old), got["found"], {"Boats": "Papa's boats"}) == 12
    assert "Papa's boats" in index.folders()
    src = tmp_path / "new"
    photo(src / "a.jpg", (190, 20, 20), n=50)
    photo(src / "b.jpg", (20, 190, 20), n=51)
    run = sort_images(src, lib, Fake(), SortOptions(ocr=False))
    where = {r.source.name: r.category for r in run.results}
    assert where == {"a.jpg": "Papa's boats", "b.jpg": "Nature/Water"}
    assert before == sorted(p.stat().st_mtime_ns for p in old.rglob("*.jpg")), "your folders aren't touched"
    assert taught.lessons_from(index) == [{"source": str(old), "folders": ["Papa's boats"], "photos": 12}]
    # Teaching again replaces; forgetting goes back to how it was.
    taught.learn(index, str(old), got["found"], {"Boats": "Ships"})
    assert [x["folders"] for x in taught.lessons_from(index)] == [["Ships"]]
    taught.forget(index, str(old))
    assert index.taught() is None


def test_unchecked_photos_move_after_teaching(old, tmp_path):
    lib, src = tmp_path / "lib", tmp_path / "new"
    photo(src / "a.jpg", (190, 20, 20), n=50)
    sort_images(src, lib, Fake(), SortOptions(ocr=False))
    index = Index(lib)
    taught.learn(index, str(old), taught.look(old, Fake(), [])["found"], {"Boats": "Boats of ours"})
    assert [m["to"] for m in refile_unchecked(lib, index, Fake(), SortOptions(ocr=False))] == ["Boats of ours"]


def test_an_own_photo_you_check_elsewhere_corrects_it():
    rows = [(emb("red", i).tobytes(), "Boats") for i in range(12)]
    t = taught.Taught.from_rows(rows)
    assert t.folder(emb("red", 99)) == "Boats"
    assert t.folder(emb("green", 99)) is None
    t = taught.Taught.from_rows(rows, [(emb("red", 95 + i).tobytes(), "Cars") for i in range(6)])
    assert t.folder(emb("red", 97)) is None
    assert taught.Taught.from_rows(rows[:3]) is None


def test_bad_folder_names_cannot_be_taught(tmp_path):
    index = Index(tmp_path / "lib")
    with pytest.raises(ValueError):
        taught.learn(index, "x", {"a": [(emb("red"), None)]}, {"a": "../out"})


# --- words -------------------------------------------------------------------------
@pytest.mark.parametrize("typed, english", [
    ("दरिया", "river"), ("દરિયો", "sea"), ("સૂર્યાસ્ત", "sunset"), ("लाल गाड़ी", "red car"),
    ("कुत्तों की तस्वीरें", "dog"), ("લગ્નના ફોટા", "wedding"), ("ગોવામાં દરિયો ૨૦૨૪", "Goa sea 2024"),
    ("पेड़ों के बीच घर", "tree house"), ("बीच", "beach"), ("samundar", "sea"), ("पेड़ो", "tree"),
    ("मुंबई", "Mumbai"), ("हिन्दुस्तान", "India"), ("हिंदुस्तान", "India"),
])
def test_words(typed, english):
    assert words.english(typed) == (english, [])


def test_english_is_left_alone_and_unknown_words_are_told():
    assert words.english("red car, 2024") == ("red car, 2024", [])
    assert words.english("man on a bench") == ("man on a bench", [])
    assert words.english("લાલ ઝઝઝ") == ("red", ["ઝઝઝ"])
    assert words.english("ઝઝઝ") == ("ઝઝઝ", ["ઝઝઝ"])


def test_names_by_sound():
    names = ["Asha Patel", "Puja", "Smit", "Lyon"]
    assert words.english("આશાનો જન્મદિવસ", names)[0] == "Asha birthday"
    assert words.english("पूजा", names)[0] == "Puja"          # your friend, not the prayer
    assert words.english("पूजा", ["Raju"])[0].startswith("Hindu prayer")
    assert words.english("સ્મિત", names)[0] == "Smit"
    assert words.english("કૂતરો", names)[0] == "dog"


def test_no_word_means_two_things_by_accident():
    """The first line wins, so a word listed twice is a mistake."""
    seen, twice = {}, []
    for line in words.FILE.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            english_word, *forms = line.split("|")
            assert len(forms) == 3, line
            for f in ",".join(forms).split(","):
                key = words._norm(f).strip()
                if key and seen.setdefault(key, english_word) != english_word:
                    twice.append((f, seen[key], english_word))
    assert not twice


# --- hiding details --------------------------------------------------------------------
def numbers(size=(400, 300)):
    im = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(im)
    for x in range(100, 200, 10):
        d.rectangle((x, 100, x + 4, 150), fill="black")
    return im


def test_nothing_of_a_hidden_part_is_left():
    im = numbers()
    box = [0.25, 1 / 3, 0.25, 1 / 6]
    solid = np.asarray(edit.cover(im, [[*box, "solid"]]))
    assert len(np.unique(solid[100:150, 100:200].reshape(-1, 3), axis=0)) == 1
    blur = np.asarray(edit.cover(im, [[*box, "blur"]]).convert("L"))[100:150, 100:200]
    # The stripes were 5 pixels wide; a blurred part has no detail that fine.
    assert np.abs(np.diff(blur.astype(int), axis=1)).max() < 40
    assert (np.asarray(edit.cover(im, [[*box, "blur"]]))[:99] == np.asarray(im)[:99]).all()


@pytest.mark.parametrize("bad", [[[0, 0, 1, 1, "smudge"]], [[0, 0, 1]], [["a", 0, 1, 1, "blur"]], [[0, 0, 5, 1, "blur"]]])
def test_bad_hidden_parts(bad):
    with pytest.raises(ValueError):
        edit.clean({"turn": 0, "crop": None, "hide": bad})


@pytest.fixture
def lib(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    exif = Image.Exif()
    exif[0x9003] = "2020:01:02 08:30:00"
    numbers().save(src / "card.jpg", quality=95, exif=exif)
    photo(src / "plain.jpg", (200, 10, 10))
    sort_images(src, tmp_path / "lib", Fake(), SortOptions(ocr=False))
    return ReviewApp(tmp_path / "lib", ["Nature/Water"])


def by_name(app):
    return {p["name"]: p for p in app.images("all", None)}


def test_hiding_with_turning_and_going_back(lib):
    card = by_name(lib)["card.jpg"]
    first = lib.image_path(card["id"]).read_bytes()
    # Turned right, what was at x 100-200, y 100-150 is at x 150-200, y 100-200 of 300 x 400.
    hide = [[0.5, 0.25, 1 / 6, 0.25, "solid"]]
    item, before = lib.edit(card["id"], {"turn": 90, "crop": None, "hide": hide})
    assert before is None and item["edited"]["hide"][0][4] == "solid"
    with Image.open(lib.image_path(card["id"])) as im:
        assert im.size == (300, 400)
        a = np.asarray(im.convert("L")).astype(int)
    assert a[105:195, 155:195].max() < 60 and a[:90].min() > 200
    # Cropping afterwards keeps it hidden.
    lib.edit(card["id"], {"turn": 90, "crop": [0.4, 0.2, 0.4, 0.4], "hide": hide})
    lib.edit(card["id"], None)
    assert lib.image_path(card["id"]).read_bytes() == first


def test_faces_are_found_where_the_turned_photo_shows_them(lib, monkeypatch):
    from localsort import faces

    class Engine:
        def faces(self, im):
            return [{"box": (0.5, 0.2, 0.2, 0.3)}]

    card = by_name(lib)["card.jpg"]["id"]
    with pytest.raises(ValueError, match="face grouping"):
        monkeypatch.setattr(faces, "models_installed", lambda: False)
        lib.find_faces(card)
    monkeypatch.setattr(faces, "models_installed", lambda: True)
    monkeypatch.setattr(faces, "FaceEngine", Engine)
    lib.edit(card, {"turn": 90, "crop": None})
    (x, y, w, h), = lib.find_faces(card)
    # Turned right it is at 0.5, 0.5, 0.3 x 0.2; a little wider all round.
    assert (x, y, w, h) == pytest.approx((0.464, 0.476, 0.372, 0.248), abs=0.001)


# --- when and where ---------------------------------------------------------------------
def test_date_and_place_by_hand(lib):
    p = by_name(lib)
    ids = [p["card.jpg"]["id"], p["plain.jpg"]["id"]]
    files = [lib.image_path(i).read_bytes() for i in ids]
    r = lib.when_where({"ids": ids, "day": "2019-05-04", "place": [21.1702, 72.8311]})
    now = by_name(lib)
    assert now["card.jpg"]["taken"] == "2019-05-04T08:30:00"  # it knew the time
    assert now["plain.jpg"]["taken"] == "2019-05-04T12:00:00"  # that was only the file's date
    m = lib.moments()
    assert m["places"][0]["town"] == "Surat" and all(x[5] == 0 and x[2] == 0 for x in m["photos"])
    assert files == [lib.image_path(i).read_bytes() for i in ids], "the files stay as they are"
    lib.when_where({"undo": r["undo"]})
    assert by_name(lib)["card.jpg"]["taken"] == "2020-01-02T08:30:00" and not lib.moments()["places"]
    with pytest.raises(ValueError):
        lib.when_where({"undo": r["undo"]})
    lib.when_where({"ids": ids[:1], "shift": -60 * 9})
    assert by_name(lib)["card.jpg"]["taken"] == "2020-01-01T23:30:00"
    # Still to the second, so best shot and "taken around the same time" can go on using it.
    assert lib.index.db.execute("SELECT dated FROM images WHERE id=?", (ids[0],)).fetchone() == ("photo",)
    lib.when_where({"ids": ids, "place": [48.85, 2.35]})
    lib.when_where({"ids": ids, "place": "none"})
    assert not lib.moments()["places"]


@pytest.mark.parametrize("bad", [{"ids": []}, {"ids": [1], "day": "2019-13-01"}, {"ids": [1], "day": 5},
                                 {"ids": [1], "place": [95, 0]}, {"ids": [1], "place": "Surat"},
                                 {"ids": [1], "shift": 10**9}, {"ids": [True]}])
def test_bad_dates_and_places(lib, bad):
    with pytest.raises(ValueError):
        lib.when_where(bad)


def test_finding_places():
    first = lambda q: (lambda r: (r["town"], r["country"]))(find_places(q)[0])  # noqa: E731
    assert first("surat") == ("Surat", "India")
    assert first("અમદાવાદ") == ("Ahmedabad", "India")
    assert first("paris") == ("Paris", "France")
    assert first("paris, texas")[1] == "United States"
    assert first("manali") == ("Manali", "India")
    assert find_places("goa")[0]["region"] == "Goa"
    assert find_places("x") == [] and find_places("qqqqzz") == []


# --- the photo book -------------------------------------------------------------------------
def test_pages_hold_every_photo_once_inside_the_paper():
    r = np.random.default_rng(3)
    for size, (W, H) in photobook.PAGES.items():
        for most in (1, 2, 4):
            ratios = [float(x) for x in r.choice([1.5, 0.67, 1.78, 0.56, 1, 3], 23)]
            pages = photobook.arrange(ratios, ["a"] * 12 + ["b"] * 11, size, most)
            assert [b[0] for p in pages for b in p.boxes] == list(range(23))
            for p in pages:
                assert 1 <= len(p.boxes) <= most
                for i, x, y, w, h in p.boxes:
                    assert x >= 13.9 and y >= 13.9 and x + w <= W - 13.9 and y + h <= H - 13.9
                    assert w / h == pytest.approx(ratios[i], rel=0.01)  # never cropped or stretched
                for a in range(len(p.boxes)):
                    for b in range(a):
                        _, ax, ay, aw, ah = p.boxes[a]
                        _, bx, by, bw, bh = p.boxes[b]
                        assert ax >= bx + bw or bx >= ax + aw or ay >= by + bh or by >= ay + ah


def test_the_pdf(tmp_path):
    exif = Image.Exif()
    exif[0x8825] = {1: "N", 2: (21.0, 10.0, 0.0), 3: "E", 4: (72.0, 49.0, 0.0)}
    exif[0x010F] = "SecretCamera"
    Image.new("RGB", (900, 600), "red").save(tmp_path / "a.jpg", exif=exif)
    Image.new("RGBA", (300, 500), (0, 0, 255, 90)).save(tmp_path / "b.png")
    (tmp_path / "c.jpg").write_bytes(b"broken")
    out = io.BytesIO()
    got = photobook.write([{"path": tmp_path / n, "caption": c} for n, c in
                           (("a.jpg", "3 May 2024, Surat"), ("b.png", "સુરત"), ("c.jpg", ""))],
                          out, "ગોવાની સફર", "May 2024", size="square")
    assert got["photos"] == 2 and got["missing"] == 1
    data = out.getvalue()
    assert data.startswith(b"%PDF-1.4") and data.rstrip().endswith(b"%%EOF")
    assert data.count(b"/Type/Page/") == got["pages"] and b"SecretCamera" not in data and b"Exif" not in data
    # The table at the end says exactly where each part starts.
    start = int(re.search(rb"startxref\n(\d+)", data).group(1))
    assert data[start:start + 4] == b"xref"
    for n, line in enumerate(data[start:].split(b"\n")[3:]):
        if line[11:16] != b"00000":
            break
        assert data[int(line[:10]):].startswith(f"{n + 1} 0 obj".encode())
    with pytest.raises(ValueError):
        photobook.write([{"path": tmp_path / "c.jpg"}], io.BytesIO())


def test_words_drawn_by_the_window_are_used(tmp_path):
    import base64

    from localsort.desktop import Shell

    Image.new("RGB", (90, 60), "red").save(tmp_path / "a.jpg")
    png = io.BytesIO()
    Image.new("RGB", (123, 45), "white").save(png, "PNG")
    drawn = Shell._drawn({"સુરત": base64.b64encode(png.getvalue()).decode()})
    out = io.BytesIO()
    photobook.write([{"path": tmp_path / "a.jpg", "caption": "સુરત"}], out, drawn=drawn)
    assert b"/Width 123/Height 45/" in out.getvalue()
    for bad in ([], {"a": "%%"}, {"a": 5}, {"a": base64.b64encode(b"no").decode()}):
        with pytest.raises(ValueError):
            Shell._drawn(bad or ["x"])


def test_letters_of_every_script_and_no_empty_boxes():
    def runs(text):
        return "".join(x for _, x in photobook._runs(text, 60, False))

    for text in ("Goa 2024", "ગોવાની સફર, 3 મે 2024", "गोवा की यात्रा", "Ōsaka, Zürich"):
        assert runs(text) == text
    fonts = [f.getname()[0] for f, _ in photobook._runs("Goa ગોવા", 60, False)]
    assert fonts == ["Familjen Grotesk", "Mukta Vaani"]
    assert "\U0010ffff" not in runs("a\U0010ffffb")


# --- updates ----------------------------------------------------------------------------------
def test_versions_compare_as_numbers():
    assert update.numbers("0.20.0") > update.numbers("0.9.9") and update.numbers("v1.0.0") > update.numbers("0.99.0")
    assert not update.from_store()


def test_the_app_asks_only_through_the_separate_process(monkeypatch, tmp_path):
    from localsort import desktop

    monkeypatch.setenv("LOCALSORT_HOME", str(tmp_path))
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"latest": "99.0.0"}), "")

    monkeypatch.setattr(desktop.subprocess, "run", run)
    shell = desktop.Shell()
    assert not calls, "never by itself"
    shell.state()
    assert not calls
    assert shell.do_check_update({}) == {"latest": "99.0.0", "newer": True}
    assert calls[0][-2:] == ["setup", "--check-update"]
    monkeypatch.setattr(desktop.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "no"))
    with pytest.raises(ValueError, match="internet"):
        shell.do_check_update({})


def test_what_it_sends(monkeypatch):
    seen = {}

    class Answer(io.BytesIO):
        def __enter__(self):
            return self

    def urlopen(req, **kw):
        seen.update(url=req.full_url, headers=dict(req.header_items()), data=req.data)
        return Answer(b'{"tag_name": "v1.2.3"}')

    monkeypatch.setattr(update.urllib.request, "urlopen", urlopen)
    assert update.newest() == "1.2.3"
    assert seen["data"] is None and set(seen["headers"]) == {"User-agent", "Accept"}
    assert seen["headers"]["User-agent"] == "localsort"
