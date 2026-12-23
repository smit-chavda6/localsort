"""LocalSort as a desktop app: one window, no terminal.

`localsort app` opens a window (or, without a desktop window library, your
browser) showing the same screen as `localsort review`, plus everything you'd
otherwise type commands for: choosing folders on first run, downloading the
model, sorting, watching folders, finding faces, setting up the locked folder,
emptying the trash, and saving ZIPs.

Privacy is unchanged: this process runs with the privacy guard on from the
start, so it can't reach the internet. The one-time model download runs as a
separate `localsort setup` process, the only part of LocalSort that downloads.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path
from urllib.parse import parse_qs, urlencode

from . import privacy

WATCH_INTERVAL = 10.0  # seconds between checks of the photo folders

DEFAULT_SETTINGS = {
    "sources": [],         # folders with photos to sort
    "library": None,       # where the sorted library goes
    "move": False,         # copy (default) or move photos into the library
    "new_folders": True,   # create folders for photos that fit none
    "learn": True,         # let the photos you checked correct the sorter
    "two_folders": True,   # list a photo in a second folder that fits nearly as well
    "together": True,      # settle unsure photos by those taken around the same time
    "faces": False,        # group faces (opt-in)
    "watch": True,         # sort new photos as they arrive while the app is open
    "theme": "system",     # system | light | dark
    "tile": 220,           # height of the photos in a grid
    "on_this_day": True,   # show photos from this date in past years on Home
    "language": "auto",    # auto (the computer's) | en | hi | gu
}


# --- settings ----------------------------------------------------------------
def read_settings() -> dict:
    from .start import config_path

    try:
        saved = json.loads(config_path().read_text(encoding="utf-8"))
        if not isinstance(saved, dict):
            saved = {}
    except (OSError, ValueError):
        saved = {}
    return {**DEFAULT_SETTINGS, **{k: v for k, v in saved.items() if k in DEFAULT_SETTINGS}}


def write_settings(settings: dict) -> None:
    from .start import config_path, save_config

    try:  # keep keys other versions may have written
        saved = json.loads(config_path().read_text(encoding="utf-8"))
        if not isinstance(saved, dict):
            saved = {}
    except (OSError, ValueError):
        saved = {}
    saved.update({k: settings[k] for k in DEFAULT_SETTINGS})
    save_config(saved)


def default_photos_folder() -> str:
    from .start import _default_photos

    return str(_default_photos())


def default_library_folder() -> str:
    from .start import cloud_service

    photos = Path(default_photos_folder())
    # Never suggest a folder that a sync program uploads.
    base = Path.home() if cloud_service(photos) else photos
    return str(base / "LocalSort Library")


def check_folders(sources: list[str], library: str) -> tuple[list[Path], Path]:
    """Validated photo folders and library folder; ValueError says what's wrong."""
    if not isinstance(sources, list) or not all(isinstance(s, str) for s in sources):
        raise ValueError("Photo folders must be a list of folder paths.")
    if not isinstance(library, str) or not library.strip():
        raise ValueError("Choose where the sorted library should go.")
    lib = Path(library.strip()).expanduser().resolve()
    paths = []
    for s in sources:
        src = Path(s.strip()).expanduser().resolve()
        if not src.is_dir():
            raise ValueError(f"Can't find the folder {src}.")
        if src == lib:
            raise ValueError("The library can't be the same folder as your photos.")
        if lib in src.parents:
            raise ValueError(f"{src} is inside the library, so LocalSort would sort its own output.")
        if src not in paths:
            paths.append(src)
    return paths, lib


def self_command() -> list[str]:
    """How to run a LocalSort command in a new process.

    A packaged app has a console twin (localsort-cli) next to the window app,
    so command output can be read; otherwise it's `python -m localsort`."""
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable)
        twin = exe.with_name("localsort-cli" + exe.suffix)
        return [str(twin if twin.is_file() else exe)]
    return [sys.executable, "-m", "localsort"]


# --- background jobs ---------------------------------------------------------
class Job:
    """One long task (sorting, downloading...) with progress for the screen."""

    def __init__(self, kind: str, title: str):
        self.id = secrets.token_hex(4)
        self.kind, self.title = kind, title
        self.state = "running"  # running | done | failed
        self.step = ""
        self.done = 0
        self.total = 0
        self.detail = ""
        self.folder = ""  # where the last photo went
        self.stopping = False
        self.process: subprocess.Popen | None = None  # a download, so it can be stopped
        self.unit = "photos"  # what done/total count: photos | bytes
        self.result: dict = {}
        self.error: str | None = None
        self.started = time.time()

    def public(self) -> dict:
        return {"id": self.id, "kind": self.kind, "title": self.title, "state": self.state,
                "step": self.step, "done": self.done, "total": self.total, "unit": self.unit,
                "detail": self.detail, "folder": self.folder, "stopping": self.stopping,
                "result": self.result, "error": self.error}


# --- native window helpers -----------------------------------------------------
class Native:
    """Folder pickers and the like. The plain version (browser mode) has none."""

    pickers = False

    def pick_folder(self, title: str, start: str | None = None) -> str | None:
        return None

    def save_file(self, title: str, name: str) -> str | None:
        return None

    def open_website(self, address: str) -> None:
        """In your own browser, which is allowed online; LocalSort isn't."""
        if sys.platform == "win32":
            os.startfile(address)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", address],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def reveal(self, path: Path) -> None:
        """Show a folder in the computer's file manager."""
        path = Path(path)
        if sys.platform == "win32":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)


class WindowNative(Native):
    """Real folder pickers and save dialogs, from the app window."""

    pickers = True

    def __init__(self):
        self.window = None  # set once the window exists

    def _dialog(self, kind: str):
        import webview

        enum = getattr(webview, "FileDialog", None)
        if enum is not None:
            return getattr(enum, kind)
        return getattr(webview, f"{kind}_DIALOG")

    def pick_folder(self, title: str, start: str | None = None) -> str | None:
        if self.window is None:
            return None
        got = self.window.create_file_dialog(self._dialog("FOLDER"),
                                             directory=start or "")
        if not got:
            return None
        return got[0] if isinstance(got, (list, tuple)) else str(got)

    def save_file(self, title: str, name: str) -> str | None:
        if self.window is None:
            return None
        kind = Path(name).suffix[1:]
        got = self.window.create_file_dialog(self._dialog("SAVE"), save_filename=name,
                                             file_types=(f"{kind.upper()} files (*.{kind})",))
        if not got:
            return None
        return got[0] if isinstance(got, (list, tuple)) else str(got)


# --- the app -----------------------------------------------------------------
class Shell:
    """Everything the desktop app does besides the review screen itself."""

    def __init__(self, native: Native | None = None, model_dir: Path | None = None):
        self.native = native or Native()
        self.model_dir = model_dir
        self.token = secrets.token_urlsafe(24)
        self.settings = read_settings()
        self.app = None  # ReviewApp for the open library
        self.job: Job | None = None
        self._job_lock = threading.Lock()  # one job at a time
        self._sort_lock = threading.Lock()  # sorting and watching take turns
        self._classifier = None
        self._clip = None
        self._watch_stop: threading.Event | None = None
        self._watch_thread: threading.Thread | None = None
        self.watch_paused = False  # after you stop a sort, until you start one again
        self._get_faces = False  # download face grouping during the first sort
        self._looked: dict = {}  # what was seen in the folders you may teach it
        self.watch_note = ""  # last thing the watcher did, for the settings screen
        if self.settings["library"] and self._library_ready(Path(self.settings["library"])):
            try:
                self.open_library(Path(self.settings["library"]))
            except Exception:
                self.app = None

    # --- state --------------------------------------------------------------
    def model_ready(self) -> bool:
        from .model import default_model_dir, model_installed

        return model_installed(self.model_dir or default_model_dir())

    @staticmethod
    def _library_ready(lib: Path) -> bool:
        return (lib / ".localsort" / "index.sqlite").is_file()

    def state(self) -> dict:
        from . import __version__, aidetect, update
        from .faces import models_installed
        from .ocr import available
        from .start import cloud_service

        photos = default_photos_folder()
        return {
            "app": True,
            "version": __version__,
            "store": update.from_store(),
            "pickers": self.native.pickers,
            "model_ready": self.model_ready(),
            "faces_ready": models_installed(),
            "ai_ready": aidetect.model_installed(),
            "ocr_ready": available(),
            "library": str(self.app.dest) if self.app else None,
            "settings": self.settings,
            "watching": bool(self._watch_thread and self._watch_thread.is_alive()
                             and not self.watch_paused),
            "library_cloud": cloud_service(self.app.dest) if self.app else None,
            "watch_note": self.watch_note,
            "job": self.job.public() if self.job else None,
            "defaults": {"photos": photos if Path(photos).is_dir() else None, "library": default_library_folder()},
        }

    # --- library ------------------------------------------------------------
    def open_library(self, lib: Path) -> None:
        from .categories import DEFAULT_CATEGORIES
        from .model import LazyClip
        from .organizer import Index
        from .review_server import ReviewApp

        lib = Path(lib).resolve()
        lib.mkdir(parents=True, exist_ok=True)
        Index(lib).commit()  # a new, empty library works too
        if self._clip is None and self.model_ready():
            self._clip = LazyClip.create(self.model_dir)
        clip = self._clip
        old = self.app
        self.app = ReviewApp(lib, list(DEFAULT_CATEGORIES), clip.image if clip else None,
                             clip=clip)
        self._apply_two_folders()
        if old is not None and old.dest != lib:
            self._classifier = None  # library folders differ per library
        self.restart_watching()

    def _apply_two_folders(self) -> None:
        app = self.app
        if app is not None:
            with app.lock:
                app.index.auto_also = bool(self.settings["two_folders"])

    def _changed(self) -> None:
        """Photos were added or removed behind the review screen's back."""
        app = self.app
        if app is not None:
            with app.lock:
                app._changed()

    def classifier(self):
        if self._classifier is None:
            from .categories import DEFAULT_CATEGORIES
            from .model import Classifier

            self._classifier = Classifier(DEFAULT_CATEGORIES, self.model_dir)
        return self._classifier

    def _options(self):
        from .organizer import SortOptions

        return SortOptions(move=bool(self.settings["move"]),
                           learn=bool(self.settings["learn"]), together=bool(self.settings["together"]),
                           new_folders=bool(self.settings["new_folders"]))

    def _face_engine(self):
        if not self.settings["faces"]:
            return None
        from .faces import FaceEngine, models_installed

        return FaceEngine() if models_installed() else None

    # --- jobs -----------------------------------------------------------------
    def start_job(self, kind: str, title: str, work) -> Job:
        with self._job_lock:
            if self.job and self.job.state == "running":
                raise ValueError(f"Please wait: {self.job.title.lower()} is still running.")
            self.watch_paused = False
            job = self.job = Job(kind, title)

        def run():
            try:
                work(job)
                job.state = "done"
            except Exception as e:  # shown on screen; the app keeps running
                job.error = str(e) or e.__class__.__name__
                job.state = "failed"
                traceback.print_exc()
            finally:
                self._changed()

        threading.Thread(target=run, daemon=True, name=f"localsort-{kind}").start()
        return job

    PART_NAMES = {"model": "Downloading the AI model that sorts photos",
                  "faces": "Downloading face grouping", "ai": "Downloading the AI-picture check"}

    def _download(self, job: Job, part: str = "model") -> None:
        """Runs `localsort setup` as its own process: the only one allowed online."""
        job.step = self.PART_NAMES[part]
        job.unit = "bytes"
        cmd = self_command()
        if self.model_dir:
            cmd += ["--model-dir", str(self.model_dir)]
        cmd += ["setup", "--progress", "--part", part]
        env = privacy.outside_env()
        kwargs = {}
        if sys.platform == "win32":
            kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, env=env, **kwargs)
        assert proc.stdout is not None
        job.process = proc
        for line in proc.stdout:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("finished"):
                break
            job.detail = f"File {msg['number']} of {msg['count']}"
            job.done, job.total = int(msg["done"]), int(msg["total"])
        err = proc.stderr.read() if proc.stderr else ""
        code = proc.wait()
        job.process = None
        if job.stopping:
            raise RuntimeError("The download was stopped.")
        if code != 0:
            last = [ln for ln in err.strip().splitlines() if ln.strip()][-1:] or ["unknown error"]
            raise RuntimeError("The download didn't finish. Check the internet connection "
                               f"and try again. ({last[0][:200]})")
        job.detail = ""
        job.unit = "photos"
        if part != "model":
            return
        self._classifier = None
        if self._clip is None and self.app is not None:
            from .model import LazyClip

            self._clip = LazyClip.create(self.model_dir)
            self.open_library(self.app.dest)  # now with picture search

    def _sort(self, job: Job, sources: list[Path]) -> None:
        from .watch import Watcher

        if not self.model_ready():
            self._download(job)
        if self.app is None:
            raise RuntimeError("Choose a library folder first.")
        job.step = "Getting ready"
        job.done = job.total = 0
        job.detail = ""
        classifier = self.classifier()
        missing = [str(s) for s in sources if not Path(s).is_dir()]
        sources = [Path(s) for s in sources if Path(s).is_dir()]
        if not sources:
            raise RuntimeError("Can't find the photo folder" + (f": {missing[0]}" if missing else "."))
        counts = {"sorted": 0, "unsure": 0, "duplicates": 0, "errors": 0}
        new_folders: set[str] = set()

        def found(n):
            job.total += n
            if n:
                job.step = "Sorting photos"

        def progress(r):
            job.done += 1
            job.detail = r.source.name
            job.folder = r.category if r.action in ("copied", "moved") else ""
            if r.action in ("copied", "moved"):
                counts["sorted"] += 1
                if r.category == "_Review":
                    counts["unsure"] += 1
                if r.new_folder:
                    new_folders.add(r.category)
            elif r.action == "skipped-duplicate":
                counts["duplicates"] += 1
            elif r.action == "error":
                counts["errors"] += 1

        with self._sort_lock:
            w = Watcher(sources, self.app.dest, classifier, self._options(), settle=0.0, log=lambda m: None)
            stop = lambda: job.stopping  # noqa: E731
            results = w.scan_once(progress, found, stop)
            if w._pending and not job.stopping:  # photos still arriving: one more look
                time.sleep(1.5)
                results += w.scan_once(progress, found, stop)
        # Some unsure photos found their place with the ones taken around them.
        counts["unsure"] = sum(r.category == "_Review" for r in results if r.action in ("copied", "moved"))
        if self._get_faces and not job.stopping:
            from .faces import models_installed

            self._get_faces = False
            if not models_installed():
                try:
                    self._download(job, "faces")
                except RuntimeError as e:  # the photos are sorted; Settings offers it again
                    job.error, job.stopping = str(e), False
        engine = None if job.stopping else self._face_engine()
        if engine is not None:
            from .faces import scan
            from .organizer import Index

            job.step, job.done, job.total, job.detail = "Finding faces", 0, 0, ""

            def face_progress(n, total):
                job.done, job.total = n, total

            scan(Index(self.app.dest), engine, face_progress, lambda: job.stopping)
        job.step = "Done"
        job.detail = ""
        job.result = {**counts, "stopped": job.stopping, "new_folders": sorted(new_folders), "missing": missing}

    def _refile(self, job: Job) -> None:
        from .organizer import Index, refile_unchecked

        if not self.model_ready():
            self._download(job)
        job.step, job.unit, job.done, job.total = "Sorting unchecked photos again", "photos", 0, 0

        def progress(done, total):
            job.done, job.total = done, total

        with self._sort_lock:
            moved = refile_unchecked(self.app.dest, Index(self.app.dest), self.classifier(),
                                     self._options(), progress, lambda: job.stopping)
        job.step = "Done"
        job.result = {"moved": len(moved), "before": moved, "stopped": job.stopping}

    # --- watching -------------------------------------------------------------
    def restart_watching(self) -> None:
        self.stop_watching()
        s = self.settings
        if s["watch"] and s["sources"] and self.app is not None and self.model_ready():
            stop = threading.Event()
            self._watch_stop = stop
            self._watch_thread = threading.Thread(target=self._watch, args=(stop,), daemon=True,
                                                  name="localsort-watch")
            self._watch_thread.start()

    def stop_watching(self) -> None:
        if self._watch_stop is not None:
            self._watch_stop.set()
        self._watch_stop = None
        self._watch_thread = None

    def _watch(self, stop: threading.Event) -> None:
        from .watch import Watcher

        watcher = None
        while not stop.wait(WATCH_INTERVAL):
            if self.job and self.job.state == "running":
                continue  # a sort is running; it covers the same folders
            if self.watch_paused:
                continue  # you stopped a sort; don't start it again behind your back
            try:
                sources = [Path(s) for s in self.settings["sources"] if Path(s).is_dir()]
                if not sources or self.app is None:
                    continue
                if watcher is None or watcher.sources != [p.resolve() for p in sources] \
                        or watcher.dest != self.app.dest:
                    watcher = Watcher(sources, self.app.dest, self.classifier(), self._options(),
                                      face_engine=self._face_engine(), log=lambda m: None)
                watcher.opts = self._options()
                results = self._watch_once(watcher)
                added = sum(r.action in ("copied", "moved") for r in results)
                if added:
                    self.watch_note = f"{time.strftime('%H:%M')}: sorted {added} new photo(s)."
                    self._changed()
            except Exception as e:  # keep watching
                self.watch_note = f"{time.strftime('%H:%M')}: problem while checking: {e}"

    def _watch_once(self, watcher) -> list:
        """One check of the folders. A big batch shows its progress like any sort."""
        job: Job | None = None

        def found(n):
            nonlocal job
            if n < 10:
                return
            with self._job_lock:
                if job is None and not (self.job and self.job.state == "running"):
                    job = self.job = Job("sort", "Sorting new photos")
                    job.step = "Sorting new photos"
                if job is not None:
                    job.total += n

        def progress(r):
            if job is not None:
                job.done += 1
                job.detail = r.source.name
                job.folder = r.category if r.action in ("copied", "moved") else ""

        with self._sort_lock:
            try:
                results = watcher.scan_once(progress, found, lambda: job is not None and job.stopping)
            except Exception as e:
                if job is not None:
                    job.error, job.state = str(e) or "Something went wrong", "failed"
                raise
        if job is not None:
            good = [r for r in results if r.action in ("copied", "moved")]
            job.result = {"sorted": len(good), "stopped": job.stopping,
                          "unsure": sum(r.category == "_Review" for r in good),
                          "new_folders": sorted({r.category for r in good if r.new_folder}),
                          "missing": []}
            job.state = "done"
        return results

    # --- requests from the screen ----------------------------------------------
    def get(self, what: str, query: dict) -> dict:
        if what == "state":
            return self.state()
        raise KeyError(what)

    def post(self, what: str, body: dict) -> dict:
        handler = getattr(self, "do_" + what.replace("-", "_"), None)
        if handler is None or not re.fullmatch(r"[a-z-]+", what):
            raise KeyError(what)
        return handler(body) or self.state()

    def do_stop(self, body: dict) -> dict:
        """Stop the running sort or scan after the photos it's working on."""
        job = self.job
        if job and job.state == "running" and job.process is not None:
            job.stopping = True
            job.process.terminate()
        elif job and job.state == "running" and job.kind in ("sort", "faces", "text", "refile", "ai", "learn", "book"):
            job.stopping = True
            self.watch_paused = job.kind == "sort"
        return None

    def do_check_folder(self, body: dict) -> dict:
        """Does a sync program upload this folder? The screen warns if so."""
        from .start import cloud_service

        path = body.get("path")
        return {"cloud": cloud_service(path) if isinstance(path, str) and path.strip() else None}

    def do_pick(self, body: dict) -> dict:
        """Native folder picker. {path: None} when cancelled or not available."""
        start = body.get("start") if isinstance(body.get("start"), str) else None
        title = body.get("title") if isinstance(body.get("title"), str) else "Choose a folder"
        path = self.native.pick_folder(title, start)
        return {"path": path, "supported": self.native.pickers}

    def do_setup(self, body: dict) -> dict:
        sources, lib = check_folders(body.get("sources"), body.get("library"))
        if not sources:
            raise ValueError("Add at least one folder with photos.")
        self.settings.update(
            sources=[str(s) for s in sources], library=str(lib),
            move=bool(body.get("move", False)), faces=bool(body.get("faces", False)),
            watch=bool(body.get("watch", True)),
            new_folders=bool(body.get("new_folders", True)),
        )
        write_settings(self.settings)
        self.open_library(lib)
        self._get_faces = self.settings["faces"]  # you ticked the box that says it's downloaded
        self.start_job("sort", "Sorting your photos", lambda job: self._sort(job, sources))
        return None

    def do_sort(self, body: dict) -> dict:
        """Sort the photo folders now, or {folder} once without adding it."""
        if self.app is None:
            raise ValueError("Choose your photos first.")
        folder = body.get("folder")
        if folder is not None:
            sources, _ = check_folders([folder], str(self.app.dest))
            if body.get("remember"):
                self.settings["sources"] = list(dict.fromkeys(
                    self.settings["sources"] + [str(sources[0])]))
                write_settings(self.settings)
                self.restart_watching()
        else:
            sources = [Path(s) for s in self.settings["sources"]]
            if not sources:
                raise ValueError("Add a photo folder in Settings first.")
        self.start_job("sort", "Sorting photos", lambda job: self._sort(job, sources))
        return None

    def do_ai_scan(self, body: dict) -> dict:
        """Check every photo not checked yet for signs that it was made with AI."""
        from . import aidetect

        if self.app is None:
            raise ValueError("Choose your photos first.")
        if not aidetect.model_installed():
            raise ValueError("Download the AI-picture check first.")

        def work(job: Job):
            from .organizer import Index

            job.step, job.unit, job.done, job.total = "Checking for AI pictures", "photos", 0, 0

            def progress(done, total):
                job.done, job.total = done, total

            try:
                job.result = aidetect.scan(Index(self.app.dest), aidetect.shared(), progress, lambda: job.stopping)
            finally:
                aidetect.release()
            job.step = "Done"

        self.start_job("ai", "Checking for AI pictures", work)
        return None

    def do_refile(self, body: dict) -> dict:
        """Sort the photos you haven't checked again, with the current sorter."""
        if self.app is None:
            raise ValueError("Choose your photos first.")
        self.start_job("refile", "Sorting again", self._refile)
        return None

    # --- folders you sorted before ------------------------------------------------
    def do_learn_look(self, body: dict) -> dict:
        """Look at the folders in {folder}. What was seen waits for do_learn."""
        from . import taught

        if self.app is None:
            raise ValueError("Choose your photos first.")
        path = body.get("folder")
        root = Path(path.strip()).expanduser().resolve() if isinstance(path, str) and path.strip() else None
        if root is None or not root.is_dir():
            raise ValueError(f"Can't find the folder {path}.")
        lib = self.app.dest
        if root == lib or lib in root.parents:
            raise ValueError("LocalSort already learns from the photos you check in the library. Choose an older folder.")

        def work(job: Job):
            from .categories import DEFAULT_CATEGORIES
            from .organizer import Index

            job.step, job.unit = "Looking at your folders", "photos"
            if not self.model_ready():
                self._download(job)
                job.step = "Looking at your folders"
            job.done = job.total = 0

            def progress(done, total):
                job.done, job.total = done, total

            folders = [*DEFAULT_CATEGORIES, *Index(lib).folders()]
            with self._sort_lock:
                clf = self.classifier()
                clf.lessons = None  # as LocalSort sees them before it has learned anything
                got = taught.look(root, clf, folders, lib, progress, lambda: job.stopping)
            self._looked = {"source": str(root), "found": got["found"], "library": lib}
            job.step = "Done"
            job.result = {"source": str(root), "folders": got["folders"], "stopped": job.stopping}

        self.start_job("learn", "Looking at your folders", work)
        return None

    def do_learn(self, body: dict) -> dict:
        """Learn the folders you chose: {choices: {your folder: LocalSort folder}}."""
        from . import taught

        if self.app is None or not self._looked or self._looked["library"] != self.app.dest:
            raise ValueError("Choose the folder again.")
        choices = body.get("choices")
        if not isinstance(choices, dict) or not choices or not all(isinstance(v, str) for v in choices.values()):
            raise ValueError("Choose at least one folder to learn.")
        with self.app.lock:
            n = taught.learn(self.app.index, self._looked["source"], self._looked["found"], choices)
            self.app._changed()
        self._looked = {}
        return {"photos": n, "folders": len(choices)}

    def do_learned(self, body: dict) -> dict:
        """What it learned from; {forget: source} forgets one."""
        from . import taught

        if self.app is None:
            return {"learned": []}
        with self.app.lock:
            if isinstance(body.get("forget"), str):
                taught.forget(self.app.index, body["forget"])
            return {"learned": taught.lessons_from(self.app.index)}

    # --- updates ----------------------------------------------------------------
    def do_check_update(self, body: dict) -> dict:
        """Ask, because you pressed the button, whether there's a newer version. A separate
        process does it: this one can't go online."""
        from . import __version__, update

        kwargs = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
        try:
            done = subprocess.run([*self_command(), "setup", "--check-update"], capture_output=True, text=True,
                                  timeout=30, env=privacy.outside_env(), **kwargs)
            latest = json.loads(done.stdout)["latest"]
        except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
            raise ValueError("LocalSort couldn't ask. Check the internet connection and try again.") from None
        return {"latest": latest, "newer": update.numbers(latest) > update.numbers(__version__)}

    def do_get_update(self, body: dict) -> dict:
        """Open the download page in your browser."""
        from . import update

        self.native.open_website(update.WEBSITE)
        return {"ok": True}

    # --- photo book ---------------------------------------------------------------
    @staticmethod
    def _drawn(asked) -> dict:
        """{text: PNG in base64} from the window, which joins the letters of every script."""
        import base64
        import io

        from PIL import Image

        out = {}
        if asked is not None and not isinstance(asked, dict):
            raise ValueError("bad request")
        for text, png in (asked or {}).items():
            try:
                im = Image.open(io.BytesIO(base64.b64decode(png, validate=True)), formats=["PNG"])
                if im.width > 8000 or im.height > 3000:
                    raise ValueError
                im.load()
            except (ValueError, TypeError, OSError):
                raise ValueError("bad request") from None
            out[text] = im
        return out

    def do_book(self, body: dict) -> dict:
        """Save a photo book: {photos: [{id, caption}], title, subtitle, cover, size, most,
        drawn}."""
        from . import photobook

        if self.app is None:
            raise ValueError("Choose your photos first.")
        asked, title, subtitle = body.get("photos"), body.get("title") or "", body.get("subtitle") or ""
        size, most = body.get("size", "a4"), body.get("most", 4)
        if (not isinstance(asked, list) or not all(isinstance(p, dict) and type(p.get("id")) is int
                                                   and isinstance(p.get("caption", ""), str) for p in asked)
                or not isinstance(title, str) or not isinstance(subtitle, str)
                or size not in photobook.PAGES or type(most) is not int or not 1 <= most <= 4):
            raise ValueError("bad request")
        drawn = self._drawn(body.get("drawn"))
        photos, cover = [], None
        for p in asked[:2000]:
            path = self.app.image_path(p["id"])
            if path is not None and not self.app.is_locked(p["id"]):
                if p["id"] == body.get("cover"):
                    cover = len(photos)
                photos.append({"path": path, "caption": p.get("caption", "")})
        if not photos:
            raise ValueError("None of these photos can be opened.")
        safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "", title).strip(" .")[:60] or "Photo book"
        target = self.native.save_file(str(body.get("dialog") or "Save photo book")[:100], f"{safe}.pdf")
        if not target:
            return {"saved": None}
        target = Path(target)
        if target.suffix.lower() != ".pdf":
            target = target.with_name(target.name + ".pdf")

        def work(job: Job):
            job.step, job.total = "Making the photo book", len(photos)

            def progress(done, total):
                job.done, job.total = done, total

            tmp = target.with_name(target.name + ".part")
            try:
                with open(tmp, "wb") as f:
                    made = photobook.write(photos, f, title.strip(), subtitle.strip(), cover, size, most,
                                           drawn, progress, lambda: job.stopping)
                tmp.replace(target)
            except InterruptedError:
                job.result = {"stopped": True}
                return
            finally:
                tmp.unlink(missing_ok=True)
            job.step = "Done"
            job.result = {"saved": str(target), "photos": made["photos"], "pages": made["pages"], "missing_photos": made["missing"]}

        self.start_job("book", "Making the photo book", work)
        return {"saved": str(target)}

    def do_download(self, body: dict) -> dict:
        """Download one part, because you asked for it: model | faces | ai."""
        part = body.get("part", "model")
        if part not in self.PART_NAMES:
            raise ValueError("unknown part")

        def work(job: Job):
            self._download(job, part)
            job.result = {"part": part}
            if part == "faces":
                self.restart_watching()  # new photos can be grouped from now on

        self.start_job("download", self.PART_NAMES[part], work)
        return None

    def do_settings(self, body: dict) -> dict:
        s = dict(self.settings)
        for key in ("move", "new_folders", "learn", "two_folders", "together", "faces", "watch",
                    "on_this_day"):
            if key in body:
                s[key] = bool(body[key])
        if body.get("theme") in ("system", "light", "dark"):
            s["theme"] = body["theme"]
        if body.get("language") in ("auto", "en", "hi", "gu"):
            s["language"] = body["language"]
        if type(body.get("tile")) is int:
            s["tile"] = min(480, max(100, body["tile"]))
        if "sources" in body:
            lib = s["library"] or str(Path.home() / ".localsort-no-library")
            sources, _ = check_folders(body["sources"], lib)
            s["sources"] = [str(p) for p in sources]
        self.settings = s
        write_settings(s)
        self._apply_two_folders()
        if {"sources", "watch", "faces"} & set(body):
            self.watch_paused = False
            self.restart_watching()
        return None

    def do_library(self, body: dict) -> dict:
        """Open another library folder (or create one)."""
        path = body.get("path")
        _, lib = check_folders(list(self.settings["sources"]), path)
        self.settings["library"] = str(lib)
        write_settings(self.settings)
        self.open_library(lib)
        return None

    def do_faces(self, body: dict) -> dict:
        from .faces import models_installed

        if self.app is None:
            raise ValueError("Choose your photos first.")
        if not models_installed():
            raise ValueError("Download face grouping first.")
        if not self.settings["faces"]:
            self.settings["faces"] = True
            write_settings(self.settings)

        def work(job: Job):
            from .faces import FaceEngine, scan
            from .organizer import Index

            job.step, job.done, job.total = "Finding faces", 0, 0

            def progress(n, total):
                job.done, job.total = n, total

            res = scan(Index(self.app.dest), FaceEngine(), progress, lambda: job.stopping)
            job.step = "Done"
            job.result = {"faces": res["faces"], "people": res.get("people", 0),
                          "scanned": res["scanned"]}

        self.start_job("faces", "Finding faces", work)
        return None

    def do_forget_faces(self, body: dict) -> dict:
        """Delete all face data and names from this library, and stop collecting it."""
        if self.app is None:
            raise ValueError("Choose your photos first.")
        self.settings["faces"] = False
        write_settings(self.settings)
        self.restart_watching()  # the watcher holds a face finder
        return {"deleted": self.app.forget_faces()}

    def do_read_text(self, body: dict) -> dict:
        """Read the text in every photo, so search finds words in any of them."""
        from PIL import Image

        from .ocr import get_reader
        from .organizer import Index

        if self.app is None:
            raise ValueError("Choose your photos first.")
        reader = get_reader()
        if reader is None:
            raise ValueError("Text reading isn't installed in this copy of LocalSort.")

        def work(job: Job):
            index = Index(self.app.dest)
            todo = index.needs_text(None)
            job.step, job.total = "Reading text in photos", len(todo)
            found = 0
            for image_id, path in todo:
                if job.stopping:
                    break
                try:
                    with Image.open(path) as im:
                        text = reader.read(im)
                    index.set_text(image_id, text)
                    index.commit()
                    found += bool(text)
                except Exception:
                    pass  # unreadable; the next run tries it again
                job.done += 1
            job.step = "Done"
            job.result = {"scanned": job.done, "found": found, "stopped": job.stopping}

        self.start_job("text", "Reading text in photos", work)
        return None

    def do_lock_setup(self, body: dict) -> dict:
        from .vault import Vault

        if self.app is None:
            raise ValueError("Choose your photos first.")
        pw = body.get("passphrase")
        if not isinstance(pw, str) or not pw:
            raise ValueError("Choose a passphrase.")
        vault = Vault(self.app.dest)
        if vault.exists():
            raise ValueError("This library already has a locked folder.")
        with self.app.lock:
            recovery = vault.create(pw)
            self.app.vault = Vault(self.app.dest)
        return {"recovery_key": recovery}

    def do_empty_trash(self, body: dict) -> dict:
        from .organizer import empty_trash

        if self.app is None:
            raise ValueError("Choose your photos first.")
        with self.app.lock:
            n = empty_trash(self.app.dest)
            self.app._changed()
        return {"deleted": n}

    def do_reveal(self, body: dict) -> dict:
        """Show the library (or a photo's folder) in the file manager."""
        if self.app is None:
            raise ValueError("Choose your photos first.")
        target = self.app.dest
        image_id = body.get("image_id")
        if isinstance(image_id, int) and not isinstance(image_id, bool):
            path = self.app.image_path(image_id)
            if path is not None:
                target = Path(path).parent
        self.native.reveal(target)
        return {"ok": True}

    def do_export(self, body: dict) -> dict:
        """Save a ZIP where you choose (the window can't use browser downloads)."""
        from . import export as exporter

        if self.app is None:
            raise ValueError("Choose your photos first.")
        params = body.get("query") or {}
        if not isinstance(params, dict) or not all(
                isinstance(k, str) and isinstance(v, str) for k, v in params.items()):
            raise ValueError("bad export request")
        query = parse_qs(urlencode(params))
        items, label, keep = self.app.export_items(query)
        safe = re.sub(r"[^A-Za-z0-9 ._-]+", "", label).strip()[:60] or "photos"
        target = self.native.save_file(str(body.get("title") or "Save ZIP")[:100], f"LocalSort - {safe}.zip")
        if not target:
            return {"saved": None}
        target = Path(target)
        if target.suffix.lower() != ".zip":
            target = target.with_suffix(".zip")
        if not keep:
            left = set(exporter.preview(items, False)["left_out"])
            items = [i for i in items if i["dest"] not in left]

        def work(job: Job):
            job.step, job.total = "Saving ZIP", len(items)
            tmp = target.with_name(target.name + ".part")
            with open(tmp, "wb") as f:
                exporter.write_zip(items, self.app.dest, f, keep_location=keep)
            tmp.replace(target)
            job.done = len(items)
            job.step = "Done"
            job.result = {"saved": str(target), "photos": len(items)}

        self.start_job("export", "Saving the ZIP", work)
        return {"saved": str(target)}


# --- starting the app ----------------------------------------------------------
def run(model_dir: Path | None = None, window: bool = True, port: int = 0) -> int:
    """Open LocalSort: in its own window if possible, else in the browser."""
    privacy.enable_offline_mode()  # nothing in this process can reach the internet
    from .review_server import AppProxy, start_server

    use_window = False
    if window:
        try:
            import webview  # noqa: F401

            use_window = True
        except Exception:
            use_window = False
    native = WindowNative() if use_window else Native()
    shell = Shell(native, model_dir)
    server, url = start_server(AppProxy(shell), port, control=shell)
    threading.Thread(target=server.serve_forever, daemon=True, name="localsort-server").start()
    try:
        if use_window:
            import webview

            # What shows for a moment before the page does: match its light or dark look.
            ground = "#161819" if read_settings().get("theme") == "dark" else "#e8ebed"
            win = webview.create_window("LocalSort", url, width=1360, height=880,
                                        min_size=(760, 560), background_color=ground,
                                        text_select=True)
            native.window = win
            try:
                # The Linux app ships Qt's web view; elsewhere pywebview picks the
                # system's own (Edge WebView2 on Windows, GTK or Qt on Linux).
                packaged_linux = getattr(sys, "frozen", False) and sys.platform.startswith("linux")
                webview.start(private_mode=True, gui="qt" if packaged_linux else None)
                return 0
            except Exception as e:  # no usable window toolkit: fall back to the browser
                print(f"Couldn't open the LocalSort window ({e}); using the browser instead.")
                native.window = None
        import webbrowser

        print("LocalSort is open in your browser (only reachable from this computer):")
        print(f"  {url}")
        print("Keep this window open while you use LocalSort; close it to quit.")
        webbrowser.open(url)
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        return 0
    finally:
        shell.stop_watching()
        server.shutdown()
        server.server_close()


def main() -> int:
    """Entry point of the `localsort-app` launcher (no terminal)."""
    return run()
