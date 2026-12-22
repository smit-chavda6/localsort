"""The desktop app's control layer: first run, sorting jobs, settings, and the
review server working before any library is open."""

import http.client
import json
import os
import threading
import time
from pathlib import Path

import pytest

from localsort import desktop
from localsort.desktop import Shell, check_folders, read_settings
from localsort.review_server import AppProxy, start_server

from test_localsort import FakeClassifier, make


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALSORT_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(Shell, "model_ready", lambda self: True)
    monkeypatch.setattr(desktop, "WATCH_INTERVAL", 0.2)
    return tmp_path


def _shell():
    s = Shell()
    s._classifier = FakeClassifier()  # no real model in tests
    return s


def _wait(shell, timeout=20):
    end = time.time() + timeout
    while shell.job and shell.job.state == "running" and time.time() < end:
        time.sleep(0.05)
    return shell.job


def test_check_folders(tmp_path):
    photos = tmp_path / "photos"
    photos.mkdir()
    srcs, lib = check_folders([str(photos)], str(tmp_path / "lib"))
    assert srcs == [photos.resolve()] and lib == (tmp_path / "lib").resolve()
    with pytest.raises(ValueError):
        check_folders([str(tmp_path / "missing")], str(tmp_path / "lib"))
    with pytest.raises(ValueError):  # library = the photos folder
        check_folders([str(photos)], str(photos))
    with pytest.raises(ValueError):  # photos inside the library
        check_folders([str(photos)], str(tmp_path))
    with pytest.raises(ValueError):
        check_folders([str(photos)], "  ")


def test_first_run_sorts_and_remembers(home):
    make(home / "photos" / "pizza.jpg", (255, 0, 0))
    make(home / "photos" / "tree.jpg", (0, 255, 0))
    shell = _shell()
    assert shell.state()["library"] is None
    shell.post("setup", {"sources": [str(home / "photos")], "library": str(home / "lib"),
                         "watch": False})
    job = _wait(shell)
    assert job.state == "done", job.error
    assert job.result["sorted"] == 2
    assert (home / "lib" / "Food").is_dir() and (home / "photos" / "pizza.jpg").is_file()  # copied
    settings = read_settings()
    assert settings["library"] == str((home / "lib").resolve()) and settings["watch"] is False
    # Next start opens the same library straight away.
    again = Shell()
    assert again.state()["library"] == str((home / "lib").resolve())
    assert again.app.summary()["total"] == 2


def test_only_one_job_at_a_time(home):
    make(home / "photos" / "a.jpg", (255, 0, 0))
    shell = _shell()
    shell.post("setup", {"sources": [str(home / "photos")], "library": str(home / "lib"),
                         "watch": False})
    if shell.job.state == "running":
        with pytest.raises(ValueError):
            shell.post("sort", {})
    _wait(shell)


def test_watching_sorts_new_photos(home):
    (home / "photos").mkdir()
    shell = _shell()
    shell.post("setup", {"sources": [str(home / "photos")], "library": str(home / "lib"),
                         "watch": True})
    _wait(shell)
    assert shell.state()["watching"]
    p = home / "photos" / "new.jpg"
    make(p, (255, 0, 0))
    old = time.time() - 120  # finished arriving long ago
    os.utime(p, (old, old))
    end = time.time() + 10
    while shell.app.summary()["total"] == 0 and time.time() < end:
        time.sleep(0.1)
    assert shell.app.summary()["total"] == 1
    shell.post("settings", {"watch": False})
    assert not shell.state()["watching"]


def test_sort_another_folder_once(home):
    (home / "photos").mkdir()
    make(home / "more" / "tree.jpg", (0, 255, 0))
    shell = _shell()
    shell.post("setup", {"sources": [str(home / "photos")], "library": str(home / "lib"),
                         "watch": False})
    _wait(shell)
    shell.post("sort", {"folder": str(home / "more")})
    assert _wait(shell).result["sorted"] == 1
    assert read_settings()["sources"] == [str((home / "photos").resolve())]  # not remembered


def test_lock_setup_and_empty_trash(home):
    make(home / "photos" / "pizza.jpg", (255, 0, 0))
    shell = _shell()
    shell.post("setup", {"sources": [str(home / "photos")], "library": str(home / "lib"),
                         "watch": False})
    _wait(shell)
    key = shell.post("lock-setup", {"passphrase": "velvet tractor ocean lamp"})["recovery_key"]
    assert len(key) > 20 and shell.app.summary()["locked"]["set_up"]
    with pytest.raises(ValueError):
        shell.post("lock-setup", {"passphrase": "again and again"})
    image_id = shell.app.images("all", None)[0]["id"]
    shell.app.act(image_id, "trash")
    assert shell.post("empty-trash", {})["deleted"] == 1
    assert shell.app.summary()["trash"]["count"] == 0


def test_unknown_actions_are_refused(home):
    shell = _shell()
    with pytest.raises(KeyError):
        shell.post("__init__", {})
    with pytest.raises(KeyError):
        shell.post("nothing", {})


def _request(url, method, path, body=None):
    host, port = url.split("/")[2].split(":")
    token = url.split("/")[3]
    c = http.client.HTTPConnection(host, int(port), timeout=10)
    headers = {"Host": f"{host}:{port}"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers.update({"Content-Type": "application/json", "X-LocalSort": "1"})
    c.request(method, f"/{token}/{path}", data, headers)
    r = c.getresponse()
    return r.status, json.loads(r.read() or b"{}")


def test_server_works_before_a_library_is_open(home):
    shell = _shell()
    server, url = start_server(AppProxy(shell), 0, control=shell)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        status, state = _request(url, "GET", "api/app/state")
        assert status == 200 and state["app"] and state["library"] is None
        status, body = _request(url, "GET", "api/summary")
        assert status == 409
        status, body = _request(url, "POST", "api/app/setup", {"sources": [], "library": "x"})
        assert status == 400 and "photos" in body["error"]
        # Changes need the header that other websites can't send.
        host, port = url.split("/")[2].split(":")
        c = http.client.HTTPConnection(host, int(port), timeout=10)
        c.request("POST", f"/{url.split('/')[3]}/api/app/download", b"{}",
                  {"Host": f"{host}:{port}", "Content-Type": "application/json"})
        assert c.getresponse().status == 403
    finally:
        server.shutdown()
        server.server_close()


def test_plain_review_server_has_no_app_actions(home):
    from localsort.organizer import Index
    from localsort.review_server import ReviewApp

    Index(home / "lib").commit()
    app = ReviewApp(home / "lib", ["Food"])
    server, url = start_server(app)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert _request(url, "GET", "api/app/state")[0] == 404
        assert _request(url, "POST", "api/app/setup", {})[0] == 404
    finally:
        server.shutdown()
        server.server_close()


def test_stop_a_sort_and_it_stays_stopped(home):
    for n in range(60):
        make(home / "photos" / f"{n}.jpg", (255, n * 4, 0))
    old = time.time() - 120
    for p in (home / "photos").iterdir():
        os.utime(p, (old, old))
    shell = _shell()
    slow = shell._classifier.classify
    shell._classifier.classify = lambda ims: (time.sleep(0.2), slow(ims))[1]
    shell.post("setup", {"sources": [str(home / "photos")], "library": str(home / "lib"), "watch": True})
    while shell.job.done == 0 and shell.job.state == "running":
        time.sleep(0.02)
    shell.post("stop", {})
    job = _wait(shell)
    assert job.state == "done" and job.result["stopped"] and 0 < job.result["sorted"] < 60
    time.sleep(1.0)  # the watcher doesn't carry on by itself
    assert shell.app.summary()["total"] == job.result["sorted"] and not shell.state()["watching"]
    shell.post("sort", {})
    assert not _wait(shell).result["stopped"]
    assert shell.app.summary()["total"] == 60
    shell.stop_watching()


def test_cloud_folders_are_recognised_and_never_suggested(home, monkeypatch):
    from localsort.start import cloud_service

    assert cloud_service("/home/me/OneDrive - Work/Pictures") == "OneDrive"
    assert cloud_service("/home/me/Dropbox/a") == "Dropbox"
    assert cloud_service("/home/me/Pictures") is None
    user = home / "user"
    (user / "OneDrive" / "Pictures").mkdir(parents=True)
    monkeypatch.setattr(Path, "home", lambda: user)
    monkeypatch.setenv("OneDrive", str(user / "OneDrive"))
    shell = _shell()
    d = shell.state()["defaults"]
    assert d["photos"] == str(user / "OneDrive" / "Pictures")  # that's where they are
    assert d["library"] == str(user / "LocalSort Library")  # but not where copies go
    assert shell.post("check-folder", {"path": d["photos"]})["cloud"] == "OneDrive"
    assert shell.post("check-folder", {"path": d["library"]})["cloud"] is None


def test_no_default_photo_folder_when_there_is_none(home, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: home / "nobody")
    for v in ("OneDrive", "OneDriveConsumer"):
        monkeypatch.delenv(v, raising=False)
    assert _shell().state()["defaults"]["photos"] is None


def test_look_settings_and_forgetting_faces(home):
    (home / "photos").mkdir()
    shell = _shell()
    shell.post("setup", {"sources": [str(home / "photos")], "library": str(home / "lib"),
                         "watch": False, "faces": True})
    _wait(shell)
    shell.post("settings", {"theme": "dark", "tile": 9999})
    shell.post("settings", {"theme": "purple"})
    assert read_settings()["theme"] == "dark" and read_settings()["tile"] == 480
    assert shell.post("forget-faces", {}) == {"deleted": 0}
    assert read_settings()["faces"] is False
