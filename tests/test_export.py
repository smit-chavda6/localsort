import io
import json
import threading
import zipfile
from pathlib import Path

import pytest
from PIL import Image

from localsort import cli
from localsort.export import remove_location, select, strip_jpeg_location, write_zip
from localsort.organizer import Index, SortOptions, lock_image, sort_images
from localsort.review_server import ReviewApp, start_server
from localsort.vault import Vault

from test_localsort import FakeClassifier
from test_review import req

GPS = {1: "N", 2: (51.0, 30.0, 12.5), 3: "W", 4: (0.0, 7.0, 39.0)}


def photo_bytes(color, fmt="JPEG", gps=True, xmp_gps=False):
    im = Image.new("RGB", (64, 48), color)
    for x in range(64):  # some detail so the JPEG data isn't trivial
        im.putpixel((x, 10), (x * 4 % 256, 0, 255 - x * 4 % 256))
    exif = Image.Exif()
    exif[0x0110] = "TestCam"
    exif[0x0132] = "2024:05:01 10:00:00"
    if gps:
        exif[0x8825] = GPS
    buf = io.BytesIO()
    kw = {"exif": exif} if fmt == "JPEG" else {"exif": exif.tobytes()}
    im.save(buf, fmt, **kw)
    data = buf.getvalue()
    if xmp_gps:  # add an XMP block recording a location after the EXIF block
        xmp = (b"http://ns.adobe.com/xap/1.0/\x00<x:xmpmeta><rdf:Description "
               b"exif:GPSLatitude='51,30.2N' exif:GPSLongitude='0,7.6W'/></x:xmpmeta>")
        seg = b"\xff\xe1" + len(xmp + b"..").to_bytes(2, "big") + xmp
        data = data[:2] + seg + data[2:]
    return data


def gps_of(data):
    exif = Image.open(io.BytesIO(data)).getexif()
    return dict(exif.get_ifd(0x8825)) if 0x8825 in exif else None


def scan_data(data):
    return data[data.index(b"\xff\xda"):]


# ------------------------------------------------------------------ location removal
def test_jpeg_location_removed_without_touching_the_picture():
    original = photo_bytes((200, 50, 50))
    assert gps_of(original)
    cleaned, changed = strip_jpeg_location(original)
    assert changed and gps_of(cleaned) is None
    exif = Image.open(io.BytesIO(cleaned)).getexif()
    assert exif[0x0110] == "TestCam" and exif[0x0132] == "2024:05:01 10:00:00"
    assert scan_data(cleaned) == scan_data(original)  # image data byte-identical


def test_xmp_location_is_removed_too():
    original = photo_bytes((10, 90, 200), xmp_gps=True)
    cleaned, changed = remove_location(original, "x.jpg")
    assert changed and b"GPSLatitude" not in cleaned and gps_of(cleaned) is None
    assert scan_data(cleaned) == scan_data(original)


def test_other_formats():
    plain = photo_bytes((1, 2, 3), gps=False)
    assert remove_location(plain, "p.jpg") == (plain, False)
    png = photo_bytes((5, 6, 7), fmt="PNG")
    cleaned, changed = remove_location(png, "p.png")
    assert changed and gps_of(cleaned) is None
    a, b = Image.open(io.BytesIO(png)), Image.open(io.BytesIO(cleaned))
    assert a.tobytes() == b.tobytes()  # PNG is lossless: same pixels
    webp = photo_bytes((8, 9, 10), fmt="WEBP")
    assert remove_location(webp, "p.webp") == (None, False)  # can't strip safely


# ------------------------------------------------------------------ library export
@pytest.fixture
def library(tmp_path):
    src = tmp_path / "in"
    src.mkdir()
    (src / "pizza.jpg").write_bytes(photo_bytes((255, 0, 0)))  # Food (FakeClassifier: red)
    (src / "forest.jpg").write_bytes(photo_bytes((0, 255, 0), gps=False))  # Nature
    (src / "id.jpg").write_bytes(photo_bytes((0, 0, 255)))  # Documents
    (src / "trip.webp").write_bytes(photo_bytes((0, 250, 10), fmt="WEBP"))  # Nature, has GPS
    dest = tmp_path / "Sorted"
    sort_images(src, dest, FakeClassifier(), SortOptions(ocr=False))
    return tmp_path, dest, Index(dest)


def names_in(zip_path_or_bytes):
    zf = zipfile.ZipFile(zip_path_or_bytes if isinstance(zip_path_or_bytes, Path)
                         else io.BytesIO(zip_path_or_bytes))
    return zf, sorted(zf.namelist())


def test_zip_mirrors_library_and_removes_locations(library):
    tmp, dest, index = library
    items = select(index, folders=["Food", "Nature"])
    out = tmp / "out.zip"
    stats = write_zip(items, dest, out)
    zf, names = names_in(out)
    assert [n.split("/")[0] for n in names] == ["Food", "Nature"]  # WebP with GPS left out
    assert stats.skipped_location == [n for n in [next(
        str(Path(i["dest"]).relative_to(dest)) for i in items if i["dest"].endswith(".webp"))]]
    pizza = next(n for n in names if n.endswith("pizza.jpg"))
    assert gps_of(zf.read(pizza)) is None and stats.location_removed == 1
    assert zf.getinfo(pizza).compress_type == zipfile.ZIP_STORED
    # keep_location: everything as it is
    stats = write_zip(items, dest, tmp / "keep.zip", keep_location=True)
    zf, names = names_in(tmp / "keep.zip")
    assert len(names) == 3 and gps_of(zf.read(pizza)) == GPS


def test_locked_photos_are_never_exported(library):
    tmp, dest, index = library
    Vault(dest).create("velvet tractor ocean lamp", scrypt_n=2 ** 12)
    doc = next(i for i in index.list_images() if i["category"] == "Documents")
    lock_image(dest, index, doc["id"], Vault(dest))
    assert all(i["category"] != "Documents" for i in select(index))
    assert select(index, folders=["Documents"]) == []


def test_filters(library):
    tmp, dest, index = library
    assert {Path(i["dest"]).name for i in select(index, folders=["nature"])} == {
        "forest.jpg", "trip.webp"}  # folder names ignore case
    year = int(index.list_images()[0]["taken"][:4])
    assert len(select(index, year=year)) == 4 and select(index, year=1999) == []
    assert [Path(i["dest"]).name for i in select(index, query="pizza")] == ["pizza.jpg"]


def test_cli_export(library, capsys):
    tmp, dest, index = library
    out = tmp / "food"
    try:
        assert cli.main(["export", str(dest), str(out), "--folder", "Food"]) == 0
        text = capsys.readouterr().out
        assert "Exported 1 photo(s)" in text and "Removed the location from 1" in text
        assert (tmp / "food.zip").is_file()  # .zip added
        assert cli.main(["export", str(dest), str(tmp / "food.zip"), "--folder", "Food"]) == 2
        assert cli.main(["export", str(dest), str(tmp / "n.zip"), "--folder", "Nature"]) == 0
        assert "Left out trip.webp" in capsys.readouterr().out
        assert cli.main(["export", str(dest), str(tmp / "x.zip"), "--folder", "Nope"]) == 1
    finally:
        from localsort import privacy

        privacy.disable_offline_mode()


def test_review_screen_export(library):
    tmp, dest, index = library
    app = ReviewApp(dest, ["Food"])
    srv, _ = start_server(app)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port, token = srv.server_address[1], app.token
    try:
        info = json.loads(req(port, "GET", f"/{token}/api/export-preview?folder=Nature")[2])
        assert info["files"] == 1 and info["with_location"] == 1
        assert info["left_out_names"] == ["trip.webp"] and "left_out" not in info
        status, headers, data = req(port, "GET", f"/{token}/export.zip?folder=Nature")
        assert status == 200 and headers["Content-Type"] == "application/zip"
        assert 'filename="LocalSort - Nature.zip"' in headers["Content-Disposition"]
        zf, names = names_in(data)
        assert [n.rsplit("/", 1)[1] for n in names] == ["forest.jpg"]
        status, _, data = req(port, "GET", f"/{token}/export.zip?folder=Nature&keep_location=1")
        assert len(names_in(data)[1]) == 2
        assert req(port, "GET", "/wrong/export.zip")[0] == 404  # needs the secret link
    finally:
        srv.shutdown()
        srv.server_close()
