import json
import os
import threading
from pathlib import Path

import pytest
from PIL import Image

from localsort import cli
from localsort.duplicates import find_groups
from localsort.model import Prediction
from localsort.organizer import (
    Index, SortOptions, lock_image, locked_items, sort_images, unlock_image,
)
from localsort.review_server import ReviewApp, start_server
from localsort.vault import LOCKED_FOLDER, Vault, VaultError, WrongPassphrase
from localsort.watch import Watcher

from test_review import req

PASS = "velvet tractor ocean lamp"
FAST = 2 ** 12  # quick key stretching for tests; real vaults use 2**17


class DocClassifier:
    """'passport*' / 'id*' files are Documents (sensitive), others People."""

    def classify(self, images):
        out = []
        for im in images:
            name = Path(im.filename).name
            cat = "Documents" if name.startswith(("passport", "id")) else "People"
            emb = [1.0, 0.0, 0.0] if cat == "Documents" else [0.0, 1.0, 0.0]
            import numpy as np

            out.append(Prediction(cat, 0.9, {cat: 0.9}, embedding=np.array(emb, np.float32)))
        return out


def photo(path: Path, color=(200, 30, 30)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (64, 48), color).save(path)
    return path


@pytest.fixture
def library(tmp_path):
    src = tmp_path / "inbox"
    photo(src / "passport_scan.png")
    photo(src / "holiday.png", (30, 200, 30))
    dest = tmp_path / "Sorted"
    sort_images(src, dest, DocClassifier(), SortOptions(ocr=False))
    index = Index(dest)
    ids = {Path(r["dest"]).name: r["id"] for r in index.list_images()}
    index.set_text(ids["passport_scan.png"], "PASSPORT\nP<GBRSMITH<<JANE\nNo 501234987")
    index.commit()
    vault = Vault(dest)
    recovery = vault.create(PASS, scrypt_n=FAST)
    return src, dest, index, ids, vault, recovery


def all_bytes_under(folder: Path) -> bytes:
    return b"".join(p.read_bytes() for p in folder.rglob("*") if p.is_file())


# ------------------------------------------------------------------ vault
def test_vault_rejects_wrong_secrets_and_detects_tampering(tmp_path):
    v = Vault(tmp_path)
    rk = v.create(PASS, scrypt_n=FAST)
    blob = v.encrypt(b"photo bytes", {"name": "id.jpg"})
    with pytest.raises(WrongPassphrase):
        Vault(tmp_path).unlock("velvet tractor ocean lamb")
    opened = Vault(tmp_path).unlock(recovery_key=rk.lower().replace("-", " "))
    assert opened.decrypt(blob) == ({"name": "id.jpg"}, b"photo bytes")
    for i in (5, 40, 60, len(blob) - 1):  # key, header, photo: any change is caught
        bad = bytearray(blob)
        bad[i] ^= 1
        with pytest.raises(VaultError):
            opened.decrypt(bytes(bad))
    with pytest.raises(VaultError):
        Vault(tmp_path / "x").create("short")


def test_change_passphrase_keeps_recovery_key(tmp_path):
    v = Vault(tmp_path)
    rk = v.create(PASS, scrypt_n=FAST)
    blob = v.encrypt(b"x", {"n": 1})
    v.change_passphrase("a brand new passphrase", passphrase=PASS)
    with pytest.raises(WrongPassphrase):
        Vault(tmp_path).unlock(PASS)
    assert Vault(tmp_path).unlock("a brand new passphrase").header(blob) == {"n": 1}
    assert Vault(tmp_path).unlock(recovery_key=rk).header(blob) == {"n": 1}
    Vault(tmp_path).change_passphrase("forgot it so reset", recovery_key=rk)
    assert Vault(tmp_path).unlock("forgot it so reset").header(blob) == {"n": 1}


# ------------------------------------------------------------------ locking
def test_locked_photo_leaves_no_name_text_or_pixels_in_the_library(library):
    src, dest, index, ids, vault, _ = library
    original = (dest / "Documents").rglob("passport_scan.png").__next__().read_bytes()
    res = lock_image(dest, index, ids["passport_scan.png"], vault)
    assert not any(dest.rglob("passport_scan.png"))
    everything = all_bytes_under(dest)
    for secret in (b"passport_scan", b"SMITH", b"501234987", original[-200:]):
        assert secret not in everything, secret
    # Only random names in the locked folder.
    names = [p.name for p in (dest / LOCKED_FOLDER).iterdir()]
    assert all(n == "vault.json" or (n.endswith(".lsv") and len(n) == 28) for n in names)
    # The original LocalSort copied from still exists: you're told.
    assert str(src / "passport_scan.png") in res["still_unlocked"]


def test_locked_photos_are_hidden_from_everything(library):
    src, dest, index, ids, vault, _ = library
    lock_image(dest, index, ids["passport_scan.png"], vault)
    assert [Path(r["dest"]).name for r in index.list_images()] == ["holiday.png"]
    assert index.search("passport") == [] and index.search("smith") == []
    assert find_groups(index) == []
    assert index.category_counts() == {"People": {"total": 1, "unreviewed": 1}}


def test_unlock_restores_the_exact_photo_and_its_text(library):
    src, dest, index, ids, vault, _ = library
    before = next((dest / "Documents").rglob("passport_scan.png")).read_bytes()
    lock_image(dest, index, ids["passport_scan.png"], vault)
    opened = Vault(dest).unlock(PASS)
    (image_id, blob), = locked_items(index)
    assert opened.header(blob.read_bytes())["name"] == "passport_scan.png"
    item = unlock_image(dest, index, image_id, opened)
    assert Path(item["dest"]).read_bytes() == before
    assert item["category"] == "Documents"
    assert len(index.search("smith")) == 1
    assert not list((dest / LOCKED_FOLDER).glob("*.lsv"))


def test_resorting_a_locked_photo_does_not_create_an_unlocked_copy(library):
    src, dest, index, ids, vault, _ = library
    lock_image(dest, index, ids["passport_scan.png"], vault)
    run = sort_images(src, dest, DocClassifier(), SortOptions(ocr=False))
    by = {r.source.name: r.action for r in run.results}
    assert by["passport_scan.png"] == "skipped-duplicate"
    assert not any(dest.rglob("passport_scan.png"))


def test_sort_and_watch_can_lock_sensitive_photos_automatically(tmp_path):
    src = tmp_path / "inbox"
    photo(src / "id_card.png")
    photo(src / "beach.png", (30, 30, 200))
    dest = tmp_path / "Sorted"
    with pytest.raises(ValueError):  # no locked folder yet
        sort_images(src, dest, DocClassifier(), SortOptions(ocr=False, lock_sensitive=True))
    Vault(dest).create(PASS, scrypt_n=FAST)
    run = sort_images(src, dest, DocClassifier(),
                      SortOptions(ocr=False, lock_sensitive=True, move=True))
    got = {r.source.name: r.locked for r in run.results}
    assert got == {"id_card.png": True, "beach.png": False}
    assert not any(dest.rglob("id_card.png")) and not (src / "id_card.png").exists()
    # The watcher does the same, without the passphrase.
    photo(src / "id_new.png", (10, 10, 10))
    os.utime(src / "id_new.png", (1, 1))
    w = Watcher([src], dest, DocClassifier(),
                SortOptions(ocr=False, lock_sensitive=True, move=True))
    assert [r.locked for r in w.scan_once()] == [True]
    assert len(locked_items(Index(dest))) == 2


def test_watcher_does_not_store_file_names(tmp_path):
    src = tmp_path / "inbox"
    photo(src / "passport_secret.png")
    os.utime(src / "passport_secret.png", (1, 1))
    dest = tmp_path / "Sorted"
    Watcher([src], dest, DocClassifier(), SortOptions(ocr=False)).scan_once()
    rows = Index(dest).db.execute("SELECT path FROM watch_seen").fetchall()
    assert rows and all(r[0].startswith("sha256:") and "passport" not in r[0] for r in rows)


# ------------------------------------------------------------------ review screen
@pytest.fixture
def server(library):
    src, dest, index, ids, vault, _ = library
    app = ReviewApp(dest, ["People", "Documents"])
    srv, _ = start_server(app)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield app, srv.server_address[1], app.token, ids
    srv.shutdown()
    srv.server_close()


H = {"X-LocalSort": "1"}


def test_review_screen_lock_unlock_flow(server, monkeypatch):
    app, port, token, ids = server
    pid = ids["passport_scan.png"]
    status, _, data = req(port, "POST", f"/{token}/api/images/{pid}/lock", {}, H)
    assert status == 200 and json.loads(data)["summary"]["locked"]["count"] == 1

    # Closed: nothing about the photo can be read.
    closed = json.loads(req(port, "GET", f"/{token}/api/locked")[2])
    assert closed["open"] is False and closed["images"] == [] and closed["count"] == 1
    for path in (f"thumb/{pid}", f"image/{pid}", f"api/images/{pid}/text"):
        assert req(port, "GET", f"/{token}/{path}")[0] == 403, path

    # Wrong passphrase, then right.
    assert req(port, "POST", f"/{token}/api/vault/unlock", {"passphrase": "nope nope nope"}, H)[0] == 403
    assert req(port, "POST", f"/{token}/api/vault/unlock", {"passphrase": PASS})[0] == 403  # no header
    assert req(port, "POST", f"/{token}/api/vault/unlock", {"passphrase": PASS}, H)[0] == 200
    opened = json.loads(req(port, "GET", f"/{token}/api/locked")[2])
    assert [i["name"] for i in opened["images"]] == ["passport_scan.png"]
    assert req(port, "GET", f"/{token}/thumb/{pid}")[2][:2] == b"\xff\xd8"
    assert "SMITH" in json.loads(req(port, "GET", f"/{token}/api/images/{pid}/text")[2])["text"]

    # Idle too long: locks itself again.
    import localsort.review_server as rs

    monkeypatch.setattr(rs, "AUTO_LOCK_SECONDS", -1)
    assert json.loads(req(port, "GET", f"/{token}/api/locked")[2])["open"] is False
    monkeypatch.setattr(rs, "AUTO_LOCK_SECONDS", 600)

    req(port, "POST", f"/{token}/api/vault/unlock", {"passphrase": PASS}, H)
    status, _, data = req(port, "POST", f"/{token}/api/images/{pid}/unlock-file", {}, H)
    assert status == 200 and json.loads(data)["image"]["name"] == "passport_scan.png"
    assert req(port, "POST", f"/{token}/api/vault/lock", {}, H)[0] == 200
    assert json.loads(req(port, "GET", f"/{token}/api/summary")[2])["locked"]["open"] is False


# ------------------------------------------------------------------ command line
def test_cli_setup_lock_list_unlock(tmp_path, monkeypatch, capsys):
    src = tmp_path / "inbox"
    photo(src / "passport_scan.png")
    dest = tmp_path / "Sorted"
    sort_images(src, dest, DocClassifier(), SortOptions(ocr=False))
    answers = iter([PASS, PASS])
    monkeypatch.setattr(cli, "_ask_secret", lambda prompt: next(answers))
    try:
        assert cli.main(["lock-setup", str(dest)]) == 0
        out = capsys.readouterr().out
        assert "RECOVERY KEY" in out
        assert cli.main(["lock", str(dest), "--sensitive"]) == 0
        assert "Locked passport_scan.png" in capsys.readouterr().out
        monkeypatch.setattr(cli, "_ask_secret", lambda prompt: PASS)
        assert cli.main(["locked", str(dest)]) == 0
        assert "Documents" in capsys.readouterr().out
        monkeypatch.setattr(cli, "_ask_secret", lambda prompt: "wrong wrong wrong")
        assert cli.main(["unlock", str(dest), "--all"]) == 1
        monkeypatch.setattr(cli, "_ask_secret", lambda prompt: PASS)
        assert cli.main(["unlock", str(dest), "--all"]) == 0
        assert any(dest.rglob("passport_scan.png"))
    finally:
        from localsort import privacy

        privacy.disable_offline_mode()


def test_background_refresh_does_not_keep_the_locked_folder_open(server, monkeypatch):
    """The screen asks for a summary every few seconds; that isn't you using it."""
    import time

    app, port, token, ids = server
    pid = ids["passport_scan.png"]
    req(port, "POST", f"/{token}/api/images/{pid}/lock", {}, H)
    req(port, "POST", f"/{token}/api/vault/unlock", {"passphrase": PASS}, H)
    summary = lambda: json.loads(req(port, "GET", f"/{token}/api/summary")[2])["locked"]["open"]
    app._vault_used = used = time.time() - 300
    assert summary() is True and app._vault_used == used
    req(port, "GET", f"/{token}/thumb/{pid}")  # looking at a photo is using it
    assert app._vault_used > used
    app._vault_used = time.time() - 601
    assert summary() is False
    assert req(port, "GET", f"/{token}/thumb/{pid}")[0] == 403


def test_change_passphrase_on_screen(server, library, monkeypatch):
    app, port, token, _ = server
    recovery = library[5]
    url = f"/{token}/api/vault/passphrase"
    monkeypatch.setattr("time.sleep", lambda s: None)
    assert req(port, "POST", url, {"new": "another long phrase", "passphrase": "wrong wrong"}, H)[0] == 400
    assert req(port, "POST", url, {"new": "another long phrase"}, H)[0] == 400
    assert req(port, "POST", url, {"new": "short", "passphrase": PASS}, H)[0] == 400
    app.unlock_vault(PASS)  # still the old one
    assert req(port, "POST", url, {"new": "another long phrase", "recovery_key": recovery}, H)[0] == 200
    assert not app.vault_status()["open"]  # closed: open it with the new one
    with pytest.raises(VaultError):
        app.unlock_vault(PASS)
    app.unlock_vault("another long phrase")
