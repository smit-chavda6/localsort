import os
from pathlib import Path

import pytest
from PIL import Image

from localsort.organizer import Index, SortOptions
from localsort.review_server import ReviewApp
from localsort.watch import Watcher

from test_localsort import FakeClassifier, make


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


def age(path: Path, seconds_ago: float, now: float):
    os.utime(path, (now - seconds_ago, now - seconds_ago))


@pytest.fixture
def setup(tmp_path):
    inbox = tmp_path / "Downloads"
    inbox.mkdir()
    dest = tmp_path / "Sorted"
    clock = Clock(1_000_000.0)
    logs = []
    w = Watcher([inbox], dest, FakeClassifier(), SortOptions(ocr=False), settle=5,
                log=logs.append, clock=clock)
    return inbox, dest, clock, w


def sorted_names(results):
    return sorted(r.source.name for r in results if r.action in ("copied", "moved"))


def test_new_file_waits_until_it_stops_changing(setup):
    inbox, dest, clock, w = setup
    make(inbox / "pizza.jpg", (255, 0, 0))
    age(inbox / "pizza.jpg", 1, clock.t)  # just arrived
    assert w.scan_once() == []  # first sighting: wait
    clock.t += 10
    assert sorted_names(w.scan_once()) == ["pizza.jpg"]  # unchanged and settled
    assert any(dest.rglob("pizza.jpg"))


def test_file_still_being_written_is_not_touched(setup):
    inbox, dest, clock, w = setup
    f = inbox / "big.jpg"
    make(f, (255, 0, 0))
    age(f, 1, clock.t)
    w.scan_once()
    # It grows before the next check (download still in progress).
    with open(f, "ab") as fh:
        fh.write(b"\0" * 100)
    clock.t += 10
    age(f, 0, clock.t)
    assert w.scan_once() == []
    clock.t += 10
    assert sorted_names(w.scan_once()) == ["big.jpg"]


def test_old_files_are_sorted_on_first_check(setup):
    inbox, dest, clock, w = setup
    make(inbox / "old.jpg", (0, 255, 0))
    age(inbox / "old.jpg", 3600, clock.t)
    assert sorted_names(w.scan_once()) == ["old.jpg"]


def test_partial_and_empty_files_are_ignored(setup):
    inbox, dest, clock, w = setup
    import io

    buf = io.BytesIO()
    Image.new("RGB", (32, 32), (255, 0, 0)).save(buf, "JPEG")
    (inbox / "photo.jpg.part").write_bytes(buf.getvalue())  # download in progress
    (inbox / "IMG_2024.jpg.crdownload").write_bytes(buf.getvalue())
    (inbox / "empty.jpg").write_bytes(b"")  # placeholder created before the data arrives
    for p in inbox.iterdir():
        age(p, 3600, clock.t)
    assert w.scan_once() == []


def test_handled_files_are_not_sorted_again_even_after_restart(setup):
    inbox, dest, clock, w = setup
    make(inbox / "a.jpg", (255, 0, 0))
    make(inbox / "b.jpg", (0, 255, 0))
    for p in inbox.iterdir():
        age(p, 3600, clock.t)
    assert sorted_names(w.scan_once()) == ["a.jpg", "b.jpg"]
    assert w.scan_once() == []  # copies remembered
    w2 = Watcher([inbox], dest, FakeClassifier(), SortOptions(ocr=False), clock=clock)
    assert w2.scan_once() == []  # still remembered after a restart
    # A genuinely new photo is picked up.
    make(inbox / "c.jpg", (0, 0, 255))
    age(inbox / "c.jpg", 3600, clock.t)
    assert sorted_names(w2.scan_once()) == ["c.jpg"]


def test_move_mode_empties_the_inbox(setup):
    inbox, dest, clock, _ = setup
    w = Watcher([inbox], dest, FakeClassifier(), SortOptions(move=True, ocr=False), clock=clock)
    make(inbox / "sub" / "a.jpg", (255, 0, 0))
    age(inbox / "sub" / "a.jpg", 3600, clock.t)
    assert sorted_names(w.scan_once()) == ["a.jpg"]
    assert not (inbox / "sub" / "a.jpg").exists()


def test_several_folders(tmp_path):
    a, b = tmp_path / "Downloads", tmp_path / "Screenshots"
    a.mkdir()
    b.mkdir()
    clock = Clock(1_000_000.0)
    make(a / "x.jpg", (255, 0, 0))
    make(b / "y.jpg", (0, 255, 0))
    for p in (a / "x.jpg", b / "y.jpg"):
        age(p, 3600, clock.t)
    w = Watcher([a, b], tmp_path / "Sorted", FakeClassifier(), SortOptions(ocr=False), clock=clock)
    assert sorted_names(w.scan_once()) == ["x.jpg", "y.jpg"]


def test_bad_setups_are_refused(tmp_path):
    lib = tmp_path / "Sorted"
    (lib / "Food").mkdir(parents=True)
    with pytest.raises(ValueError):
        Watcher([lib / "Food"], lib, FakeClassifier(), SortOptions())  # inside the library
    with pytest.raises(NotADirectoryError):
        Watcher([tmp_path / "missing"], lib, FakeClassifier(), SortOptions())
    # The library inside a watched folder is fine: it's skipped when scanning.
    inbox = tmp_path / "Pictures"
    make(inbox / "a.jpg", (255, 0, 0))
    age(inbox / "a.jpg", 3600, 1_000_000.0)
    w = Watcher([inbox], inbox / "Sorted", FakeClassifier(), SortOptions(ocr=False),
                clock=Clock(1_000_000.0))
    assert sorted_names(w.scan_once()) == ["a.jpg"]
    assert w.scan_once() == []  # its own output isn't picked up


def test_broken_file_is_not_retried_until_it_changes(setup):
    inbox, dest, clock, w = setup
    bad = inbox / "broken.jpg"
    bad.write_bytes(b"not a jpeg")
    age(bad, 3600, clock.t)
    assert [r.action for r in w.scan_once()] == ["error"]
    assert w.scan_once() == []  # not retried every 10 seconds
    Image.new("RGB", (32, 32), (255, 0, 0)).save(bad, "JPEG")  # fixed (re-downloaded)
    age(bad, 3600, clock.t)
    assert sorted_names(w.scan_once()) == ["broken.jpg"]


def test_open_review_screen_sees_photos_the_watcher_adds(setup):
    inbox, dest, clock, w = setup
    make(inbox / "a.jpg", (255, 0, 0))
    age(inbox / "a.jpg", 3600, clock.t)
    w.scan_once()
    app = ReviewApp(dest, ["Food"])
    assert app.summary()["total"] == 1
    make(inbox / "b.jpg", (0, 255, 0))
    age(inbox / "b.jpg", 3600, clock.t)
    w.scan_once()  # a different connection, like a separate `localsort watch` process
    assert app.summary()["total"] == 2
