"""Watch folders: sort new photos automatically as they arrive.

Point it at folders where photos land: Downloads, a Screenshots folder, or the
folder your phone's photos sync to (iCloud Photos, Google Photos or OneDrive on
your computer). It checks them every few seconds, on this computer only.

Safety:
- A file is only sorted once it has stopped changing (same size and time on two
  checks, and a few seconds old), so photos that are still downloading or
  syncing are never touched half-written.
- Copy is the default, so the original stays where it was. Photos already in
  the library (same content) are skipped.
- Handled files are remembered in the library's index, so restarting the
  watcher doesn't re-read everything.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from .organizer import Index, SortOptions, SortResult, find_images, path_key, sort_images

# Downloads in progress often use these names until they finish.
PARTIAL_SUFFIXES = (".part", ".crdownload", ".download", ".tmp", ".partial")
DEFAULT_SETTLE = 5.0  # a file must be at least this many seconds old...
OLD_ENOUGH = 60.0  # ...and unchanged since the last check, unless it's older than this


@dataclass
class Watcher:
    sources: list[Path]
    dest: Path
    classifier: object
    opts: SortOptions
    settle: float = DEFAULT_SETTLE
    log: Callable[[str], None] = print
    clock: Callable[[], float] = time.time
    face_engine: object = None  # set to group faces in new photos (opt-in)
    _pending: dict[Path, tuple[int, float]] = field(default_factory=dict)
    _index: Index | None = None

    def __post_init__(self):
        self.sources = [Path(s).resolve() for s in self.sources]
        self.dest = Path(self.dest).resolve()
        for s in self.sources:
            if not s.is_dir():
                raise NotADirectoryError(f"Watch folder not found: {s}")
            if s == self.dest or self.dest in s.parents:
                raise ValueError(f"Can't watch {s}: it's inside the library {self.dest}, "
                                 "so LocalSort would sort its own output.")

    @property
    def index(self) -> Index:
        if self._index is None:
            self._index = Index(self.dest)
        return self._index

    # --- bookkeeping -------------------------------------------------------
    def _seen(self, path: Path, key: tuple[int, float]) -> bool:
        # Remembered by a fingerprint of the path, not the file name itself.
        row = self.index.db.execute(
            "SELECT size, mtime FROM watch_seen WHERE path=?", (path_key(path),)
        ).fetchone()
        return row is not None and (row[0], row[1]) == key

    def _remember(self, path: Path, key: tuple[int, float], status: str) -> None:
        self.index.db.execute(
            "INSERT OR REPLACE INTO watch_seen(path, size, mtime, status) VALUES (?,?,?,?)",
            (path_key(path), key[0], key[1], status),
        )

    # --- one check -----------------------------------------------------------
    def ready_files(self, source: Path) -> list[tuple[Path, tuple[int, float]]]:
        """Files in `source` that are new and have finished arriving."""
        now = self.clock()
        ready = []
        try:
            candidates = find_images(source, self.opts.recursive, exclude=self.dest)
        except OSError as e:  # folder unplugged or renamed: try again next time
            self.log(f"Can't read {source}: {e}")
            return []
        for p in candidates:
            if p.name.lower().endswith(PARTIAL_SUFFIXES):
                continue
            try:
                st = p.stat()
            except OSError:
                continue  # vanished between listing and checking
            key = (st.st_size, st.st_mtime)
            if st.st_size == 0 or self._seen(p, key):
                continue
            age = now - st.st_mtime
            if (self._pending.get(p) == key and age >= self.settle) or age >= OLD_ENOUGH:
                ready.append((p, key))
                self._pending.pop(p, None)
            else:
                self._pending[p] = key  # check again next time
        # Forget pending files that disappeared.
        for p in [p for p in self._pending if not p.exists()]:
            del self._pending[p]
        return ready

    def scan_once(self, progress: Callable[[SortResult], None] | None = None,
                  found: Callable[[int], None] | None = None,
                  should_stop: Callable[[], bool] = lambda: False) -> list[SortResult]:
        """Sort what's ready. found(n) is told how many photos each folder has ready."""
        results: list[SortResult] = []
        for source in self.sources:
            ready = self.ready_files(source)
            if found:
                found(len(ready))
            if not ready:
                continue
            keys = dict(ready)
            run = sort_images(source, self.dest, self.classifier, self.opts,
                              progress=progress, files=[p for p, _ in ready],
                              should_stop=should_stop)
            for r in run.results:
                # Remember copies and failures; moved files are gone anyway.
                if r.action != "moved" and r.source in keys:
                    self._remember(r.source, keys[r.source],
                                   "error" if r.action == "error" else r.action)
            self.index.commit()
            results += run.results
        if self.face_engine is not None and any(r.action in ("copied", "moved") for r in results):
            from .faces import scan

            scan(self.index, self.face_engine)
        return results

    def run(self, interval: float = 10.0, progress=None, should_stop=lambda: False) -> int:
        """Check every `interval` seconds until Ctrl+C. Returns photos sorted."""
        total = 0
        try:
            while not should_stop():
                try:
                    done = self.scan_once(progress)
                except Exception as e:  # keep watching even if one check fails
                    self.log(f"{datetime.now():%H:%M:%S}  Problem while checking: {e}")
                    done = []
                total += sum(r.action in ("copied", "moved") for r in done)
                if should_stop():
                    break
                time.sleep(interval)
        except KeyboardInterrupt:
            pass
        return total
