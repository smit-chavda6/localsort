"""Command line interface.

    localsort start                      # the easy way: guided, then opens the review screen
    localsort setup                      # one-time model download (only online step)
    localsort sort ~/Pictures/Inbox ~/Pictures/Sorted [--move] [--dry-run]
    localsort undo ~/Pictures/Sorted
    localsort watch ~/Downloads ~/Pictures/Sorted   # keep sorting new photos
    localsort review ~/Pictures/Sorted   # check and correct categories in your browser
    localsort duplicates ~/Pictures/Sorted
    localsort blurry ~/Pictures/Sorted
    localsort search ~/Pictures/Sorted red car
    localsort empty-trash ~/Pictures/Sorted
    localsort export ~/Pictures/Sorted ~/Desktop/food.zip --folder Food
    localsort privacy-check
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import privacy


def _cmd_app(args) -> int:
    from .desktop import run

    return run(args.model_dir, window=not args.browser, port=args.port)


def _cmd_setup(args) -> int:
    if args.check_update:
        import json

        from .update import newest

        try:
            print(json.dumps({"latest": newest()}))
        except Exception as e:
            print(e, file=sys.stderr)
            return 1
        return 0
    from .setup_model import PARTS, download_model

    parts = tuple(args.part or PARTS)
    if getattr(args, "progress", False):
        # For the desktop app: one JSON line per update, nothing else on stdout.
        import json

        last = {"t": 0.0}

        def progress(name, number, count, done, total):
            import time

            now = time.monotonic()
            if done == total or now - last["t"] > 0.2:
                last["t"] = now
                print(json.dumps({"file": name, "number": number, "count": count,
                                  "done": done, "total": total}), flush=True)

        download_model(args.model_dir, log=lambda _m: None, progress=progress, parts=parts)
        print(json.dumps({"finished": True}), flush=True)
        return 0
    size = sum({"model": 214, "faces": 39, "ai": 181}[p] for p in parts)
    print(f"This downloads AI model files (~{size} MB) once. No images or personal data are sent.")
    download_model(args.model_dir, parts=parts)
    return 0


def _cmd_privacy_check(args) -> int:
    privacy.enable_offline_mode()
    ok = True
    print("Trying to reach the internet with the privacy guard on:")
    for name, blocked in privacy.self_test():
        print(f"  [{'BLOCKED' if blocked else 'NOT BLOCKED'}] {name}")
        ok &= blocked
    print("All network access is blocked." if ok else "WARNING: something got through.")
    return 0 if ok else 1


def _cmd_ai_check(args) -> int:
    privacy.enable_offline_mode()
    from . import aidetect

    say = {"made": "made with AI, the file itself says", "edited": "edited with AI, the file itself says",
           "likely": "likely made with AI", "maybe": "can't tell", "unlikely": "no signs of AI",
           "small": "too small to tell"}
    try:
        detector = aidetect.Detector()
    except (FileNotFoundError, RuntimeError) as e:
        print(e, file=sys.stderr)
        return 2
    bad = 0
    for path in args.pictures:
        try:
            a = aidetect.answer(*aidetect.check(Path(path), detector))
        except Exception as e:
            print(f"{path}: couldn't be opened ({e})", file=sys.stderr)
            bad = 1
            continue
        score = "" if a["score"] is None else f" (looks {a['score']:.0%} AI)"
        print(f"{path}: {say[a['verdict']]}{score}")
    print("This is a guess, not proof: some AI pictures are missed, and some real photos look AI-made.")
    return bad


def _cmd_sort(args) -> int:
    privacy.enable_offline_mode()  # before any model or image is loaded
    from .categories import load_categories
    from .model import ClipClassifier
    from .organizer import SortOptions, sort_images

    cats = load_categories(args.categories)
    try:
        clf = ClipClassifier(cats, args.model_dir)
    except FileNotFoundError as e:
        print(e, file=sys.stderr)
        return 2
    opts = SortOptions(
        move=args.move,
        dry_run=args.dry_run,
        min_confidence=args.min_confidence,
        by_month=args.by_month,
        recursive=not args.no_recursive,
        ocr=not args.no_ocr,
        ocr_all=args.ocr_all,
        lock_sensitive=args.lock_sensitive,
        new_folders=not args.no_new_folders,
    )
    from .ocr import available

    if opts.ocr and not available():
        print("Note: text reading (OCR) isn't installed, so documents won't be searchable.\n"
              "      Install it with: pip install rapidocr-onnxruntime")
    dest = Path(args.dest)

    def show(r):
        rel = r.dest.relative_to(dest.resolve()) if r.dest and r.dest.is_relative_to(dest.resolve()) else r.dest
        msg = f"{r.confidence:5.0%}  {r.source.name}  ->  {rel}  [{r.action}]"
        if r.learned:
            msg += "  (learned from your reviews)"
        if r.locked:
            msg = f"{r.confidence:5.0%}  {r.source.name}  ->  locked folder (encrypted)  [{r.action}]"
        elif r.filed_by_text:
            msg += "  (filed by its text: it's mostly text)"
        elif r.text_chars:
            msg += f"  (read {r.text_chars} characters of text)"
        for p in r.still_unlocked:
            msg += f"\n       Note: an unlocked copy still exists: {p}"
        if r.error:
            msg += f"  {r.error}"
        print(msg)

    try:
        run = sort_images(Path(args.source), dest, clf, opts, progress=None if args.quiet else show)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    if args.faces and not args.dry_run:
        from .faces import scan
        from .organizer import Index

        engine = _face_engine()
        if engine is not None:
            res = scan(Index(dest), engine)
            print(f"\nFaces: found {res['faces']} in {res['scanned']} photo(s); "
                  f"{res['people']} people in the library.")
    print("\nSummary" + (" (dry run, nothing changed)" if args.dry_run else f" (run {run.run_id})"))
    for cat, n in run.counts().items():
        print(f"  {cat:<14} {n}")
    made = sorted({r.category for r in run.results if r.new_folder})
    if made:
        print("New folders for photos that fit no other: " + ", ".join(made))
    if not args.dry_run:
        print(f"Index saved locally in {dest.resolve() / '.localsort'}")
    return 0


def _cmd_watch(args) -> int:
    privacy.enable_offline_mode()  # before any model or image is loaded
    from datetime import datetime

    from .categories import load_categories
    from .model import ClipClassifier
    from .organizer import SortOptions
    from .watch import Watcher

    if len(args.folders) < 2:
        print("Give at least one folder to watch, then the library folder, e.g.\n"
              "  localsort watch ~/Downloads ~/Pictures/Sorted", file=sys.stderr)
        return 2
    *sources, dest = (Path(f) for f in args.folders)
    try:
        clf = ClipClassifier(load_categories(args.categories), args.model_dir)
    except FileNotFoundError as e:
        print(e, file=sys.stderr)
        return 2
    opts = SortOptions(move=args.move, min_confidence=args.min_confidence,
                       by_month=args.by_month, ocr=not args.no_ocr, ocr_all=args.ocr_all,
                       lock_sensitive=args.lock_sensitive,
                       new_folders=not args.no_new_folders)
    if args.lock_sensitive:
        from .vault import Vault

        if not Vault(dest).exists():
            print(f"--lock-sensitive needs a locked folder: localsort lock-setup {dest}",
                  file=sys.stderr)
            return 2
        if not args.move:
            print("Note: with copying, the unencrypted original of each locked photo stays in "
                  "the watched folder. Add --move so only the encrypted copy remains.")
    engine = None
    if args.faces:
        engine = _face_engine()
        if engine is None:
            return 2
    try:
        watcher = Watcher(sources, dest, clf, opts, settle=args.settle, face_engine=engine)
    except (NotADirectoryError, ValueError) as e:
        print(e, file=sys.stderr)
        return 2
    library = watcher.dest

    def show(r):
        when = f"{datetime.now():%H:%M:%S}"
        if r.action == "error":
            print(f"{when}  {r.source.name}: skipped ({r.error})", flush=True)
        elif r.action == "skipped-duplicate":
            print(f"{when}  {r.source.name}: already in the library", flush=True)
        elif r.locked:
            print(f"{when}  {r.source.name} -> locked folder (encrypted)", flush=True)
        else:
            rel = r.dest.relative_to(library) if r.dest.is_relative_to(library) else r.dest
            note = ""
            if r.filed_by_text:
                note = "  (filed by its text)"
            elif r.learned:
                note = "  (learned from your reviews)"
            print(f"{when}  {r.source.name} -> {rel}  {r.confidence:.0%}{note}", flush=True)

    if args.once:
        done = watcher.scan_once(show)
        # A single pass shouldn't wait for "still arriving" files: report them.
        if watcher._pending:
            print(f"{len(watcher._pending)} file(s) still arriving; run again to sort them.")
        print(f"Sorted {sum(r.action in ('copied', 'moved') for r in done)} photo(s).")
        return 0
    names = ", ".join(str(s) for s in watcher.sources)
    print(f"Watching {names}")
    print(f"Sorting new photos into {library} ({'moving' if args.move else 'copying'} them). "
          "Everything stays on this computer. Press Ctrl+C to stop.", flush=True)
    total = watcher.run(interval=args.interval, progress=show)
    print(f"\nStopped. Sorted {total} photo(s) this session.")
    return 0


def _ask_secret(prompt: str) -> str:
    import getpass

    return getpass.getpass(prompt)


def _open_vault(library: Path, use_recovery: bool = False):
    """Ask for the passphrase (or recovery key) and unlock. None if it fails."""
    from .vault import Vault, VaultError

    vault = Vault(library)
    if not vault.exists():
        print("This library has no locked folder yet. Set one up with:\n"
              f"  localsort lock-setup {library}", file=sys.stderr)
        return None
    try:
        if use_recovery:
            return vault.unlock(recovery_key=_ask_secret("Recovery key: "))
        return vault.unlock(_ask_secret("Passphrase for the locked folder: "))
    except VaultError as e:
        print(e, file=sys.stderr)
        return None


def _report_lock(result: dict, library: Path) -> None:
    for p in result["still_unlocked"]:
        print(f"    Note: an unlocked copy or very similar photo still exists: {p}")


def _cmd_lock_setup(args) -> int:
    privacy.enable_offline_mode()
    from .vault import Vault, VaultError

    from .organizer import Index

    library = Path(args.dest).resolve()
    library.mkdir(parents=True, exist_ok=True)
    Index(library)  # works on a new, empty library too, before the first sort
    vault = Vault(library)
    if vault.exists():
        print("This library already has a locked folder. "
              "To change its passphrase: localsort lock-passphrase", file=sys.stderr)
        return 2
    print("Choose a passphrase for the locked folder. Photos you lock are encrypted with it.\n"
          "A few unrelated words work well, e.g. 'velvet tractor ocean lamp'.")
    first = _ask_secret("New passphrase: ")
    if _ask_secret("Type it again: ") != first:
        print("The two passphrases don't match. Nothing was set up.", file=sys.stderr)
        return 1
    try:
        recovery = vault.create(first)
    except VaultError as e:
        print(e, file=sys.stderr)
        return 1
    print("\nLocked folder ready.\n")
    print("RECOVERY KEY (shown only once):\n")
    print(f"    {recovery}\n")
    print("Write it down or save it in a password manager, NOT on this computer.\n"
          "If you forget your passphrase, it's the only way to open your locked photos.\n"
          "If both are lost, the photos cannot be recovered by anyone.")
    return 0


def _cmd_lock(args) -> int:
    privacy.enable_offline_mode()
    from .organizer import is_sensitive
    from .organizer import lock_image
    from .vault import Vault

    index = _open_library(args.dest)
    if index is None:
        return 2
    library = Path(args.dest).resolve()
    vault = Vault(library)
    if not vault.exists():
        print(f"Set up the locked folder first: localsort lock-setup {args.dest}", file=sys.stderr)
        return 2
    targets: list[int] = []
    if args.sensitive:
        targets += [r["id"] for r in index.list_images() if is_sensitive(r["category"])]
    for name in args.photos:
        p = Path(name)
        p = (p if p.is_absolute() else Path.cwd() / p).resolve()
        if not p.exists():
            p = (library / name).resolve()
        row = index.db.execute(
            "SELECT id FROM images WHERE dest=? AND action IN ('copied','moved')", (str(p),)
        ).fetchone()
        if row is None:
            print(f"Not a photo in this library: {name}", file=sys.stderr)
            return 2
        targets.append(row[0])
    if not targets:
        print("Nothing to lock. Name photos in the library, or use --sensitive to lock "
              "everything in Documents.")
        return 0
    for image_id in dict.fromkeys(targets):
        name = Path(index.get(image_id)["dest"]).name
        result = lock_image(library, index, image_id, vault)
        print(f"Locked {name}")
        _report_lock(result, library)
    print(f"\n{len(set(targets))} photo(s) encrypted into {vault.folder}.")
    return 0


def _cmd_locked(args) -> int:
    privacy.enable_offline_mode()
    from .organizer import locked_items

    index = _open_library(args.dest)
    if index is None:
        return 2
    items = locked_items(index)
    if not items:
        print("The locked folder is empty.")
        return 0
    opened = _open_vault(Path(args.dest).resolve(), args.recovery)
    if opened is None:
        return 1
    for image_id, blob in items:
        try:
            h = opened.header(blob.read_bytes())
            when = (h.get("taken") or "")[:10]
            print(f"  {image_id:>5}  {h['rel_path']}  {when}")
        except Exception as e:
            print(f"  {image_id:>5}  (can't read: {e})")
    print(f"\n{len(items)} locked photo(s). Move one back with: localsort unlock {args.dest} NUMBER")
    return 0


def _cmd_unlock(args) -> int:
    privacy.enable_offline_mode()
    from .organizer import locked_items, unlock_image

    index = _open_library(args.dest)
    if index is None:
        return 2
    items = dict(locked_items(index))
    wanted = list(items) if args.all else args.numbers
    if not wanted:
        print("Name the photos to move out (numbers from `localsort locked`), or use --all.")
        return 2
    missing = [n for n in wanted if n not in items]
    if missing:
        print(f"Not in the locked folder: {', '.join(map(str, missing))}", file=sys.stderr)
        return 2
    opened = _open_vault(Path(args.dest).resolve(), args.recovery)
    if opened is None:
        return 1
    library = Path(args.dest).resolve()
    for n in wanted:
        item = unlock_image(library, index, n, opened)
        print(f"Moved out: {Path(item['dest']).relative_to(library)}")
    return 0


def _cmd_lock_passphrase(args) -> int:
    privacy.enable_offline_mode()
    from .vault import Vault, VaultError

    vault = Vault(Path(args.dest))
    if not vault.exists():
        print("This library has no locked folder.", file=sys.stderr)
        return 2
    old = _ask_secret("Recovery key: " if args.recovery else "Current passphrase: ")
    new = _ask_secret("New passphrase: ")
    if _ask_secret("Type it again: ") != new:
        print("The two passphrases don't match. Nothing changed.", file=sys.stderr)
        return 1
    try:
        if args.recovery:
            vault.change_passphrase(new, recovery_key=old)
        else:
            vault.change_passphrase(new, passphrase=old)
    except VaultError as e:
        print(e, file=sys.stderr)
        return 1
    print("Passphrase changed. Your recovery key still works.")
    return 0


def _face_engine(model_dir_unused=None):
    from .faces import FaceEngine, models_installed

    if not models_installed():
        print("Face models aren't installed. Run `localsort setup` once (needs internet "
              "only for that download).", file=sys.stderr)
        return None
    return FaceEngine()


def _print_people(index) -> None:
    from .faces import list_people

    people = list_people(index)
    for p in people:
        label = p["name"] or f"Person {p['id']} (unnamed)"
        print(f"  {label:<32} {p['photos']} photo(s)")
    if people and any(p["name"] is None for p in people):
        print("\nName people in `localsort review` (People), then search by name.")


def _cmd_faces(args) -> int:
    privacy.enable_offline_mode()
    from .faces import forget_all, scan

    index = _open_library(args.dest)
    if index is None:
        return 2
    if args.forget:
        n = forget_all(index)
        print(f"Deleted all face data ({n} face(s)) and people's names from this library.")
        return 0
    if args.list:
        _print_people(index)
        return 0
    engine = _face_engine()
    if engine is None:
        return 2

    def show(n, total):
        if n == total or n % 25 == 0:
            print(f"  {n}/{total}", end="\r" if n < total else "\n", flush=True)

    print("Finding faces, on this computer. Face data stays in this library's index; "
          "`localsort faces --forget` deletes it.")
    res = scan(index, engine, show)
    print(f"Looked at {res['scanned']} new photo(s), found {res['faces']} face(s). "
          f"{res['people']} people in total ({res['new_people']} new).")
    _print_people(index)
    return 0


def _cmd_recheck(args) -> int:
    privacy.enable_offline_mode()
    from .ocr import get_reader
    from .organizer import recheck_text_categories

    index = _open_library(args.dest)
    if index is None:
        return 2
    reader = get_reader()
    if reader is None:
        print("This check needs text reading (OCR): pip install rapidocr-onnxruntime",
              file=sys.stderr)
        return 2
    library = Path(args.dest).resolve()
    changes = recheck_text_categories(library, index, args.min_confidence, args.dry_run, reader)
    for c in changes:
        name = Path(c["path"]).name
        print(f"  {name}: {c['from']} -> {c['to']}  ({c['confidence']:.0%})")
    verb = "Would move" if args.dry_run else "Moved"
    print(f"\n{verb} {len(changes)} photo(s) with no text out of Documents/Screenshots."
          + ("" if changes else " Nothing to fix."))
    if changes and not args.dry_run:
        print("Check them in `localsort review`; anything you confirm there is never moved again.")
    return 0


def _cmd_export(args) -> int:
    privacy.enable_offline_mode()
    from .export import preview, select, write_zip
    from .faces import ensure_tables, people_named
    from .model import LazyClip

    index = _open_library(args.dest)
    if index is None:
        return 2
    out = Path(args.zip)
    if out.suffix.lower() != ".zip":
        out = out.with_suffix(out.suffix + ".zip") if out.suffix else out.with_suffix(".zip")
    if out.exists() and not args.force:
        print(f"{out} already exists. Use --force to replace it.", file=sys.stderr)
        return 2
    person_id = None
    if args.person:
        ensure_tables(index.db)
        matches = people_named(index, args.person)
        if len(matches) != 1:
            names = ", ".join(p["name"] for p in matches) or "nobody"
            print(f"--person {args.person!r} matches {names}. Use a name from People.",
                  file=sys.stderr)
            return 2
        person_id = matches[0]["id"]
    clip = LazyClip.create(args.model_dir) if args.search else None
    items = select(index, args.folder, args.year, person_id, args.search, clip)
    if not items:
        print("No photos match. (Locked photos are never exported.)")
        return 1
    info = preview(items, args.keep_location)
    library = Path(args.dest).resolve()
    left_out = set(info["left_out"])
    items = [i for i in items if i["dest"] not in left_out]

    def show(n, total):
        if n == total or n % 50 == 0:
            print(f"  {n}/{total}", end="\r" if n < total else "\n", flush=True)

    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".zip.part")
    stats = write_zip(items, library, tmp, args.keep_location, show)
    tmp.replace(out)
    print(f"Exported {stats.files} photo(s), {_size(stats.bytes)}, to {out}")
    if not args.keep_location:
        print(f"Removed the location from {stats.location_removed} photo(s); "
              "the pictures themselves are unchanged.")
    for name in info["left_out_names"] + stats.skipped_location:
        print(f"  Left out {name}: it has a location that can't be removed without "
              "re-saving it. Use --keep-location to include it as is.")
    print("Locked photos are never exported.")
    return 0


def _cmd_start(args) -> int:
    from .start import main as start_main

    try:
        return start_main(reset=args.reset, open_browser=not args.no_browser)
    except (KeyboardInterrupt, EOFError):
        print("\nBye.")
        return 0


def _cmd_undo(args) -> int:
    privacy.enable_offline_mode()
    from .organizer import undo_last

    restored, skipped = undo_last(Path(args.dest))
    print(f"Undid last run: {restored} files restored, {skipped} skipped.")
    return 0


def _lazy_embedder(model_dir):
    """Returns embed(img), loading the model on first use; None if it isn't installed."""
    from .model import LazyClip

    clip = LazyClip.create(model_dir)
    return clip.image if clip else None


def _open_library(dest: str):
    from .organizer import INDEX_DIR, Index

    d = Path(dest)
    if not (d / INDEX_DIR / "index.sqlite").is_file():
        print(f"No LocalSort library in {d}. Sort some images into it first.", file=sys.stderr)
        return None
    return Index(d)


def _scan(index, model_dir) -> None:
    from .duplicates import backfill

    embedder = _lazy_embedder(model_dir)
    todo = len(index.missing_quality(want_embeddings=embedder is not None))
    if not todo:
        return
    print(f"Analysing {todo} photo(s) sorted by an older version (one time only)...")

    def show(n, total):
        if n == total or n % 25 == 0:
            print(f"  {n}/{total}", end="\r" if n < total else "\n", flush=True)

    done, failed = backfill(index, embedder, show)
    if failed:
        print(f"  {failed} photo(s) could not be read (missing or damaged).")


def _size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def _cmd_scan(args) -> int:
    privacy.enable_offline_mode()
    index = _open_library(args.dest)
    if index is None:
        return 2
    _scan(index, args.model_dir)
    print("Library is up to date.")
    return 0


def _cmd_duplicates(args) -> int:
    privacy.enable_offline_mode()
    from .duplicates import find_groups, reclaimable_bytes
    from .organizer import trash_image

    index = _open_library(args.dest)
    if index is None:
        return 2
    _scan(index, args.model_dir)
    groups = find_groups(index, args.threshold)
    if not groups:
        print("No duplicates found.")
        return 0
    dest = Path(args.dest).resolve()
    for n, g in enumerate(groups, 1):
        title = "Exact copies" if g["kind"] == "exact" else "Similar shots"
        print(f"\n{n}. {title} ({len(g['items'])} photos)")
        for it in g["items"]:
            mark = "keep  " if it["id"] == g["keep"] else "extra "
            rel = Path(it["dest"]).relative_to(dest)
            dims = f"{it['width']}x{it['height']}" if it.get("width") else "?"
            print(f"   {mark} {rel}  ({dims}, {_size(it.get('size') or 0)})")
    extra = sum(len(g["items"]) - 1 for g in groups)
    print(f"\n{len(groups)} group(s), {extra} extra photo(s), {_size(reclaimable_bytes(groups))} reclaimable.")
    if args.trash_extras:
        for g in groups:
            for it in g["items"]:
                if it["id"] != g["keep"]:
                    trash_image(dest, index, it["id"])
        print(f"Moved {extra} extra photo(s) to {dest / '_Trash'}. "
              "Restore them in `localsort review`, or delete for good with `localsort empty-trash`.")
    else:
        print("Review them with `localsort review`, or run again with --trash-extras "
              "to move every 'extra' to the trash (recoverable).")
    return 0


def _cmd_blurry(args) -> int:
    privacy.enable_offline_mode()
    index = _open_library(args.dest)
    if index is None:
        return 2
    _scan(index, args.model_dir)
    items = index.blurry(args.threshold)
    if not items:
        print("No blurry photos found.")
        return 0
    dest = Path(args.dest).resolve()
    for it in items:
        print(f"  sharpness {it['sharpness']:6.1f}  {Path(it['dest']).relative_to(dest)}")
    print(f"\n{len(items)} possibly blurry photo(s). Check them in `localsort review`.")
    return 0


def _cmd_empty_trash(args) -> int:
    privacy.enable_offline_mode()
    from .organizer import empty_trash

    index = _open_library(args.dest)
    if index is None:
        return 2
    items = index.trashed()
    if not items:
        print("The trash is empty.")
        return 0
    total = sum(it.get("size") or 0 for it in items)
    if not args.yes:
        answer = input(f"Permanently delete {len(items)} photo(s) ({_size(total)})? "
                       "This cannot be undone. Type 'delete' to confirm: ")
        if answer.strip().lower() != "delete":
            print("Nothing deleted.")
            return 1
    n = empty_trash(Path(args.dest))
    print(f"Deleted {n} photo(s) permanently.")
    return 0


def _cmd_ocr(args) -> int:
    privacy.enable_offline_mode()
    from PIL import Image

    from .ocr import OCR_CATEGORIES, get_reader
    from .organizer import REVIEW_FOLDER

    reader = get_reader()
    if reader is None:
        print("Text reading (OCR) isn't installed. Install it with:\n"
              "  pip install rapidocr-onnxruntime", file=sys.stderr)
        return 2
    index = _open_library(args.dest)
    if index is None:
        return 2
    todo = index.needs_text(None if args.all else OCR_CATEGORIES | {REVIEW_FOLDER})
    if not todo:
        print("All photos that need it have been read. Use --all to read every photo.")
        return 0
    print(f"Reading text from {len(todo)} photo(s), on this computer...")
    found = failed = 0
    for n, (image_id, path) in enumerate(todo, 1):
        try:
            with Image.open(path) as im:
                text = reader.read(im)
            index.set_text(image_id, text)
            found += bool(text)
        except Exception:
            failed += 1
        if n % 10 == 0 or n == len(todo):
            index.commit()
            print(f"  {n}/{len(todo)}", end="\r" if n < len(todo) else "\n", flush=True)
    print(f"Found text in {found} photo(s)." + (f" {failed} could not be read." if failed else ""))
    print("Search it with `localsort search` or in `localsort review`.")
    return 0


def _cmd_search(args) -> int:
    privacy.enable_offline_mode()
    from .model import LazyClip
    from .ocr import snippet
    from .picture_search import PictureSearch

    index = _open_library(args.dest)
    if index is None:
        return 2
    query = " ".join(args.words)
    dest = Path(args.dest).resolve()
    bold = sys.stdout.isatty()
    shown: set[int] = set()

    text_hits = [] if args.pictures_only else index.search(query, limit=args.limit)
    if text_hits:
        print(f"Text or file name contains {query!r}:")
    for item, words in text_hits:
        shown.add(item["id"])
        print(f"  {Path(item['dest']).relative_to(dest)}")
        snip = snippet(index.text(item["id"]) or "", words)
        if snip:
            m = f"\033[1m{snip['match']}\033[0m" if bold else f"[{snip['match']}]"
            print(f"      {snip['before']}{m}{snip['after']}")

    from .faces import ensure_tables, people_named

    ensure_tables(index.db)
    people = people_named(index, query)
    for person in people:
        print(f"Person: {person['name']} ({person['photos']} photo(s)); their photos are listed above.")
    matches, maybe = [], []
    clip = None if (args.text_only or people) else LazyClip.create(args.model_dir)
    if clip:
        matches, maybe = PictureSearch(clip).search(index, query, limit=args.limit)
        matches = [(i, sc) for i, sc in matches if i not in shown]
        maybe = [(i, sc) for i, sc in maybe if i not in shown]
    gap = "\n" if text_hits else ""
    if matches:
        print(f"{gap}Looks like {query!r}:")
        gap = "\n"
        for i, _ in matches:
            print(f"  {Path(index.get(i)['dest']).relative_to(dest)}")
    if maybe:
        print(f"{gap}Might also match:")
        for i, _ in maybe:
            print(f"  {Path(index.get(i)['dest']).relative_to(dest)}")

    total = len(text_hits) + len(matches) + len(maybe)
    if not total:
        print(f"No photos found for {query!r}.")
        unread = len(index.needs_text(None))
        if unread and not args.pictures_only:
            print(f"({unread} photo(s) haven't been read for text. `localsort ocr --all` reads them.)")
        return 1
    print(f"\n{total} photo(s) found.")
    return 0


def _cmd_review(args) -> int:
    privacy.enable_offline_mode()  # the page is served locally; nothing goes out
    from .categories import load_categories
    from .review_server import ReviewApp, run

    index = _open_library(args.dest)
    if index is None:
        return 2
    _scan(index, args.model_dir)
    index.db.close()
    from .model import LazyClip

    clip = LazyClip.create(args.model_dir)
    app = ReviewApp(Path(args.dest), list(load_categories(args.categories)),
                    clip.image if clip else None, clip=clip)
    run(app, port=args.port, open_browser=not args.no_browser)
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="localsort", description="Private, offline photo sorter.")
    p.add_argument("--model-dir", type=Path, default=None, help="where model files live")
    sub = p.add_subparsers(dest="cmd", required=True)

    ap = sub.add_parser("app", help="open LocalSort in its own window (no terminal needed)")
    ap.add_argument("--browser", action="store_true", help="use the browser instead of a window")
    ap.add_argument("--port", type=int, default=0, help=argparse.SUPPRESS)
    ap.set_defaults(fn=_cmd_app)

    st = sub.add_parser("start", help="the easy way: sort new photos, then open the review screen")
    st.add_argument("--reset", action="store_true", help="choose your folders again")
    st.add_argument("--no-browser", action="store_true", help="just print the link")
    st.set_defaults(fn=_cmd_start)

    su = sub.add_parser("setup", help="download the AI model once")
    su.add_argument("--part", action="append", choices=("model", "faces", "ai"),
                    help="only this part: the sorter, face grouping or the AI-picture check")
    su.add_argument("--progress", action="store_true", help=argparse.SUPPRESS)
    su.add_argument("--check-update", action="store_true", help="only ask whether there's a newer LocalSort")
    su.set_defaults(fn=_cmd_setup)
    sub.add_parser("privacy-check", help="prove the network is blocked").set_defaults(
        fn=_cmd_privacy_check
    )

    s = sub.add_parser("sort", help="sort images into category folders")
    s.add_argument("source")
    s.add_argument("dest")
    s.add_argument("--move", action="store_true", help="move instead of copy (default: copy)")
    s.add_argument("--dry-run", action="store_true", help="show what would happen")
    s.add_argument("--min-confidence", type=float, default=0.5,
                   help="below this, photos go to Unsure for you to check (default 0.5)")
    s.add_argument("--by-month", action="store_true", help="Category/Year/Month folders")
    s.add_argument("--categories", help="JSON file with your own categories")
    s.add_argument("--no-recursive", action="store_true", help="don't look in subfolders")
    s.add_argument("--no-ocr", action="store_true", help="don't read text from documents")
    s.add_argument("--ocr-all", action="store_true",
                   help="read text from every photo, not only documents and screenshots")
    s.add_argument("--no-new-folders", action="store_true",
                   help="don't create folders for photos that fit none (e.g. Nature/Snow)")
    s.add_argument("--lock-sensitive", action="store_true",
                   help="encrypt photos sorted into Documents into the locked folder")
    s.add_argument("--faces", action="store_true",
                   help="also find and group faces (opt-in; stays on this computer)")
    s.add_argument("-q", "--quiet", action="store_true")
    s.set_defaults(fn=_cmd_sort)

    w = sub.add_parser("watch", help="keep sorting new photos as they arrive in folders")
    w.add_argument("folders", nargs="+", metavar="FOLDER",
                   help="one or more folders to watch, then the library folder last")
    w.add_argument("--move", action="store_true", help="move instead of copy (default: copy)")
    w.add_argument("--interval", type=float, default=10.0,
                   help="seconds between checks (default 10)")
    w.add_argument("--settle", type=float, default=5.0,
                   help="seconds a new file must stay unchanged before sorting (default 5)")
    w.add_argument("--min-confidence", type=float, default=0.5)
    w.add_argument("--by-month", action="store_true")
    w.add_argument("--categories", help="JSON file with your own categories")
    w.add_argument("--no-ocr", action="store_true")
    w.add_argument("--ocr-all", action="store_true")
    w.add_argument("--no-new-folders", action="store_true",
                   help="don't create folders for photos that fit none (e.g. Nature/Snow)")
    w.add_argument("--lock-sensitive", action="store_true",
                   help="encrypt new photos in Documents into the locked folder (no passphrase needed)")
    w.add_argument("--faces", action="store_true",
                   help="also group faces in new photos (opt-in; stays on this computer)")
    w.add_argument("--once", action="store_true", help="check once and exit (for schedulers)")
    w.set_defaults(fn=_cmd_watch)

    ls = sub.add_parser("lock-setup", help="set up an encrypted locked folder")
    ls.add_argument("dest")
    ls.set_defaults(fn=_cmd_lock_setup)

    lk = sub.add_parser("lock", help="encrypt photos into the locked folder")
    lk.add_argument("dest")
    lk.add_argument("photos", nargs="*", help="photos in the library to lock")
    lk.add_argument("--sensitive", action="store_true",
                    help="lock every photo in Documents (IDs, receipts, letters)")
    lk.set_defaults(fn=_cmd_lock)

    ld = sub.add_parser("locked", help="list locked photos (asks for the passphrase)")
    ld.add_argument("dest")
    ld.add_argument("--recovery", action="store_true", help="use the recovery key")
    ld.set_defaults(fn=_cmd_locked)

    ul = sub.add_parser("unlock", help="move photos out of the locked folder")
    ul.add_argument("dest")
    ul.add_argument("numbers", nargs="*", type=int, help="numbers from `localsort locked`")
    ul.add_argument("--all", action="store_true")
    ul.add_argument("--recovery", action="store_true", help="use the recovery key")
    ul.set_defaults(fn=_cmd_unlock)

    lp = sub.add_parser("lock-passphrase", help="change the locked folder's passphrase")
    lp.add_argument("dest")
    lp.add_argument("--recovery", action="store_true",
                    help="forgot it? use the recovery key instead of the old passphrase")
    lp.set_defaults(fn=_cmd_lock_passphrase)

    ex = sub.add_parser("export", help="save photos as a ZIP (locations removed by default)")
    ex.add_argument("dest")
    ex.add_argument("zip", help="where to save the ZIP, e.g. ~/Desktop/holiday.zip")
    ex.add_argument("--folder", action="append", help="only this folder (repeatable)")
    ex.add_argument("--year", type=int, help="only photos taken in this year")
    ex.add_argument("--person", help="only photos of this person (a name from People)")
    ex.add_argument("--search", help="only photos found by this search")
    ex.add_argument("--keep-location", action="store_true",
                    help="keep GPS locations in the photos (not recommended when sharing)")
    ex.add_argument("--force", action="store_true", help="replace the ZIP if it exists")
    ex.set_defaults(fn=_cmd_export)

    rc = sub.add_parser("recheck", help="move photos with no text out of Documents/Screenshots")
    rc.add_argument("dest")
    rc.add_argument("--dry-run", action="store_true", help="show what would move")
    rc.add_argument("--min-confidence", type=float, default=0.5)
    rc.set_defaults(fn=_cmd_recheck)

    ac = sub.add_parser("ai-check", help="guess whether pictures were made with AI (on this computer)")
    ac.add_argument("pictures", nargs="+")
    ac.set_defaults(fn=_cmd_ai_check)

    fc = sub.add_parser("faces", help="group photos by person (opt-in, on this computer)")
    fc.add_argument("dest")
    fc.add_argument("--list", action="store_true", help="just list the people found so far")
    fc.add_argument("--forget", action="store_true",
                    help="delete all face data and names from this library")
    fc.set_defaults(fn=_cmd_faces)

    u = sub.add_parser("undo", help="undo the last sort into DEST")
    u.add_argument("dest")
    u.set_defaults(fn=_cmd_undo)

    d = sub.add_parser("duplicates", help="find exact copies and similar shots")
    d.add_argument("dest")
    d.add_argument("--threshold", type=float, default=0.75,
                   help="how alike in meaning 'similar shots' must be, 0-1 (default 0.75; "
                        "their pixels must match too)")
    d.add_argument("--trash-extras", action="store_true",
                   help="move every photo not marked 'keep' to the trash (recoverable)")
    d.set_defaults(fn=_cmd_duplicates)

    b = sub.add_parser("blurry", help="list photos that may be blurry")
    b.add_argument("dest")
    b.add_argument("--threshold", type=float, default=75.0,
                   help="sharpness below this is flagged (default 75)")
    b.set_defaults(fn=_cmd_blurry)

    o = sub.add_parser("ocr", help="read text from photos so you can search it")
    o.add_argument("dest")
    o.add_argument("--all", action="store_true",
                   help="every photo, not only documents, screenshots and unsure ones")
    o.set_defaults(fn=_cmd_ocr)

    se = sub.add_parser("search", help="find photos by what they show or the text in them")
    se.add_argument("dest")
    se.add_argument("words", nargs="+")
    se.add_argument("--limit", type=int, default=50)
    only = se.add_mutually_exclusive_group()
    only.add_argument("--text-only", action="store_true", help="only the text read from photos")
    only.add_argument("--pictures-only", action="store_true", help="only what photos show")
    se.set_defaults(fn=_cmd_search)

    sc = sub.add_parser("scan", help="analyse photos sorted by an older version")
    sc.add_argument("dest")
    sc.set_defaults(fn=_cmd_scan)

    et = sub.add_parser("empty-trash", help="permanently delete photos in the trash")
    et.add_argument("dest")
    et.add_argument("--yes", action="store_true", help="don't ask for confirmation")
    et.set_defaults(fn=_cmd_empty_trash)

    r = sub.add_parser("review", help="check and correct categories in your browser")
    r.add_argument("dest")
    r.add_argument("--port", type=int, default=0, help="fixed port (default: random)")
    r.add_argument("--no-browser", action="store_true", help="just print the link")
    r.add_argument("--categories", help="JSON file with your own categories")
    r.set_defaults(fn=_cmd_review)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
