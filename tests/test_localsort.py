import socket
from pathlib import Path

import pytest
from PIL import Image

from localsort import privacy
from localsort.model import Prediction
from localsort.organizer import REVIEW_FOLDER, SortOptions, sort_images, undo_last


class FakeClassifier:
    """Classifies by dominant color: red=Food, green=Nature, blue=Documents, grey=unsure."""

    def classify(self, images):
        out = []
        for im in images:
            r, g, b = im.convert("RGB").resize((1, 1)).getpixel((0, 0))
            if r > 200 and g < 50:
                out.append(Prediction("Food", 0.9, {}))
            elif g > 200 and r < 50:
                out.append(Prediction("Nature", 0.8, {}))
            elif b > 200 and r < 50:
                out.append(Prediction("Documents", 0.7, {}))
            else:
                out.append(Prediction("People", 0.2, {}))
        return out


def make(path: Path, color, exif_date=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (32, 32), color)
    if exif_date:
        exif = Image.Exif()
        exif[306] = exif_date
        im.save(path, exif=exif)
    else:
        im.save(path)


@pytest.fixture
def inbox(tmp_path):
    src = tmp_path / "inbox"
    make(src / "pizza.jpg", (255, 0, 0), "2023:07:14 12:00:00")
    make(src / "trip" / "forest.png", (0, 255, 0))
    make(src / "receipt.jpg", (0, 0, 255), "2024:01:02 09:30:00")
    make(src / "blurry.jpg", (128, 128, 128))
    (src / "notes.txt").write_text("not an image")
    (src / "broken.jpg").write_bytes(b"not really a jpeg")
    return src


def test_copy_sort_creates_category_year_folders(inbox, tmp_path):
    dest = tmp_path / "sorted"
    run = sort_images(inbox, dest, FakeClassifier(), SortOptions())
    assert (dest / "Food" / "2023" / "pizza.jpg").is_file()
    assert (dest / "Documents" / "2024" / "receipt.jpg").is_file()
    assert any((dest / "Nature").rglob("forest.png"))
    assert any((dest / REVIEW_FOLDER).rglob("blurry.jpg"))  # low confidence
    assert (inbox / "pizza.jpg").is_file()  # copy keeps originals
    assert [r for r in run.results if r.action == "error"][0].source.name == "broken.jpg"
    assert (dest / ".localsort" / "index.sqlite").is_file()


def test_dry_run_changes_nothing(inbox, tmp_path):
    dest = tmp_path / "sorted"
    run = sort_images(inbox, dest, FakeClassifier(), SortOptions(dry_run=True))
    assert not dest.exists()
    assert {r.action for r in run.results} == {"planned", "error"}


def test_duplicates_skipped_on_second_run(inbox, tmp_path):
    dest = tmp_path / "sorted"
    sort_images(inbox, dest, FakeClassifier(), SortOptions())
    run2 = sort_images(inbox, dest, FakeClassifier(), SortOptions())
    ok = [r for r in run2.results if r.action != "error"]
    assert ok and all(r.action == "skipped-duplicate" for r in ok)


def test_move_and_undo_restores_originals(inbox, tmp_path):
    dest = tmp_path / "sorted"
    sort_images(inbox, dest, FakeClassifier(), SortOptions(move=True))
    assert not (inbox / "pizza.jpg").exists()
    restored, skipped = undo_last(dest)
    assert restored == 4 and skipped == 0
    assert (inbox / "pizza.jpg").is_file()
    assert (inbox / "trip" / "forest.png").is_file()
    assert not (dest / "Food").exists()


def test_undo_copy_keeps_edited_files(inbox, tmp_path):
    dest = tmp_path / "sorted"
    sort_images(inbox, dest, FakeClassifier(), SortOptions())
    edited = dest / "Food" / "2023" / "pizza.jpg"
    edited.write_bytes(edited.read_bytes() + b"edit")
    restored, skipped = undo_last(dest)
    assert skipped == 1 and edited.exists()


def test_dest_inside_source_is_not_rescanned(inbox):
    dest = inbox / "Sorted"
    sort_images(inbox, dest, FakeClassifier(), SortOptions())
    run2 = sort_images(inbox, dest, FakeClassifier(), SortOptions())
    assert all("Sorted" not in r.source.parts for r in run2.results)


def test_privacy_guard_blocks_all_network_including_localhost_proxy():
    privacy.enable_offline_mode()
    try:
        with pytest.raises(privacy.NetworkBlockedError):
            socket.getaddrinfo("example.com", 443)
        with pytest.raises(privacy.NetworkBlockedError):
            socket.create_connection(("93.184.216.34", 80), timeout=1)
        assert all(blocked for _, blocked in privacy.self_test())
        # A proxy on localhost could relay data out, so loopback is blocked too.
        with pytest.raises(privacy.NetworkBlockedError):
            socket.create_connection(("127.0.0.1", 8080), timeout=1)
        import os
        assert "HTTPS_PROXY" not in os.environ and "https_proxy" not in os.environ
    finally:
        privacy.disable_offline_mode()


def test_real_model_sorts_while_network_is_blocked(tmp_path):
    """End-to-end with the real model, if `localsort setup` has been run."""
    from localsort.model import default_model_dir

    if not (default_model_dir() / "manifest.json").exists():
        pytest.skip("model not downloaded")
    from localsort import cli

    src = tmp_path / "in"
    make(src / "a.png", (40, 160, 40))
    try:
        assert cli.main(["sort", str(src), str(tmp_path / "out"), "-q"]) == 0
        assert privacy.is_offline()  # the guard was on during the whole run
    finally:
        privacy.disable_offline_mode()
    assert any((tmp_path / "out").rglob("a.png"))
