"""`localsort start`: the guided, double-click way to use LocalSort.

First time: asks which folder has your photos and where the sorted copy should
go, then remembers it (in ~/.localsort/config.json). Every time: downloads the
models if they're missing (the only internet use), sorts new photos (copying,
so originals are never moved or changed), then opens the review screen.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from . import privacy


def config_path() -> Path:
    base = os.environ.get("LOCALSORT_HOME") or Path.home() / ".localsort"
    return Path(base) / "config.json"


def load_config() -> dict | None:
    p = config_path()
    try:
        cfg = json.loads(p.read_text(encoding="utf-8"))
        if cfg.get("sources") and cfg.get("library"):
            return cfg
    except (OSError, ValueError):
        pass
    return None


def save_config(cfg: dict) -> None:
    p = config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def _default_photos() -> Path:
    # Windows often keeps Pictures inside OneDrive instead of the home folder.
    roots = [Path.home()] + [Path(os.environ[v]) for v in ("OneDrive", "OneDriveConsumer")
                             if os.environ.get(v)]
    for root in roots:
        for name in ("Pictures", "Photos", "My Pictures"):
            if (root / name).is_dir():
                return root / name
    return Path.home() / "Pictures"


# Folder names that sync programs use for what they upload.
_CLOUD = (("onedrive", "OneDrive"), ("dropbox", "Dropbox"), ("google drive", "Google Drive"),
          ("googledrive", "Google Drive"), ("my drive", "Google Drive"), ("icloud", "iCloud"),
          ("com~apple~clouddocs", "iCloud"), ("nextcloud", "Nextcloud"), ("owncloud", "ownCloud"),
          ("pcloud", "pCloud"), ("megasync", "MEGA"), ("box sync", "Box"))


def cloud_service(path: Path | str) -> str | None:
    """Which service uploads what's in this folder, if any ("OneDrive")."""
    p = Path(path).expanduser()
    for var in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        root = os.environ.get(var)
        if root and (p == Path(root) or Path(root) in p.parents):
            return "OneDrive"
    for part in p.parts:
        for start, name in _CLOUD:
            if part.lower().startswith(start):
                return name
    return None


def _ask(prompt: str, default: str, ask=input) -> str:
    answer = ask(f"{prompt}\n  [{default}]: ").strip().strip('"').strip("'")
    return answer or default


def _yes(prompt: str, default: bool, ask=input) -> bool:
    hint = "Y/n" if default else "y/N"
    answer = ask(f"{prompt} ({hint}): ").strip().lower()
    return default if not answer else answer.startswith("y")


def first_run(ask=input, say=print) -> dict:
    say("\nWelcome to LocalSort. Everything happens on this computer; nothing is uploaded.\n")
    while True:
        src = Path(_ask("Which folder has the photos you want sorted?",
                        str(_default_photos()), ask)).expanduser()
        if src.is_dir():
            break
        say(f"  Can't find {src}. Please type the full path of an existing folder.")
    library_default = (src / "LocalSort") if src.name else Path.home() / "LocalSort"
    while True:
        lib = Path(_ask("Where should the sorted copy go? (a new folder is fine)",
                        str(library_default), ask)).expanduser()
        lib = lib.resolve()
        if src.resolve() == lib or lib in src.resolve().parents:
            say("  That would put your photos inside the sorted folder. Choose another place.")
            continue
        try:
            lib.mkdir(parents=True, exist_ok=True)
            break
        except OSError as e:
            say(f"  Can't create {lib}: {e}")
    faces = _yes("Group photos by face too? Face data stays on this computer", False, ask)
    cfg = {"sources": [str(src.resolve())], "library": str(lib), "faces": faces}
    save_config(cfg)
    say(f"\nSaved. Photos are COPIED from {src} into {lib}; your originals are never "
        "moved or changed.\nTo change these answers later, run: localsort start --reset\n")
    return cfg


def sort_new(cfg: dict, say=print) -> int:
    """Sort photos added since last time. Returns how many were sorted."""
    from .categories import DEFAULT_CATEGORIES
    from .model import ClipClassifier
    from .organizer import SortOptions
    from .watch import Watcher

    clf = ClipClassifier(DEFAULT_CATEGORIES)
    engine = None
    if cfg.get("faces"):
        from .faces import FaceEngine, models_installed

        engine = FaceEngine() if models_installed() else None
    sources = [Path(s) for s in cfg["sources"] if Path(s).is_dir()]
    missing = [s for s in cfg["sources"] if not Path(s).is_dir()]
    for s in missing:
        say(f"Can't find {s} right now (unplugged drive?). Skipping it this time.")
    if not sources:
        return 0
    w = Watcher(sources, Path(cfg["library"]), clf, SortOptions(), settle=1.0,
                face_engine=engine, log=say)
    done = 0
    shown = {"n": 0}

    def progress(r):
        shown["n"] += 1
        if shown["n"] % 25 == 0:
            say(f"  {shown['n']} photo(s) so far…")

    # Two passes: photos still being copied in are picked up on the second one.
    for attempt in range(2):
        results = w.scan_once(progress)
        done += sum(r.action in ("copied", "moved") for r in results)
        if not w._pending:
            break
        time.sleep(1.5)
    return done


def main(reset: bool = False, open_browser: bool = True, ask=input, say=print) -> int:
    from .faces import models_installed
    from .model import default_model_dir

    cfg = None if reset else load_config()
    if cfg is None:
        cfg = first_run(ask, say)
    if not (default_model_dir() / "tokenizer.json").is_file() or not models_installed():
        say("Downloading the AI models (about 190 MB, once). Only model files are downloaded; "
            "nothing about you or your photos is sent.")
        from .setup_model import download_model

        download_model(log=say)
    privacy.enable_offline_mode()  # from here on, nothing can reach the internet
    say("Looking for new photos…")
    n = sort_new(cfg, say)
    say(f"Sorted {n} new photo(s)." if n else "No new photos since last time.")
    library = Path(cfg["library"])
    if not (library / ".localsort" / "index.sqlite").is_file():
        say("Nothing sorted yet. Add photos to your folder and open LocalSort again.")
        return 0
    if cfg.get("faces"):
        from .faces import FaceEngine, scan
        from .organizer import Index

        res = scan(Index(library), FaceEngine())
        if res["scanned"]:
            say(f"Grouped faces in {res['scanned']} photo(s).")
    say("\nOpening the review screen in your browser. Keep this window open while you use "
        "LocalSort; close it (or press Ctrl+C) when you're done.")
    from .categories import DEFAULT_CATEGORIES
    from .model import LazyClip
    from .review_server import ReviewApp, run

    clip = LazyClip.create()
    app = ReviewApp(library, list(DEFAULT_CATEGORIES), clip.image if clip else None, clip=clip)
    run(app, open_browser=open_browser)
    return 0


if __name__ == "__main__":
    sys.exit(main())
