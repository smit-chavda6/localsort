"""Command line interface.

    localsort setup                      # one-time model download (only online step)
    localsort sort ~/Pictures/Inbox ~/Pictures/Sorted [--move] [--dry-run]
    localsort undo ~/Pictures/Sorted
    localsort watch ~/Downloads ~/Pictures/Sorted   # keep sorting new photos
    localsort review ~/Pictures/Sorted   # check and correct categories in your browser
    localsort duplicates ~/Pictures/Sorted
    localsort blurry ~/Pictures/Sorted
    localsort search ~/Pictures/Sorted red car
    localsort empty-trash ~/Pictures/Sorted
    localsort privacy-check
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import privacy


def _cmd_setup(args) -> int:
    from .setup_model import download_model

    print("This downloads the AI model files (~150 MB) once. No images or personal data are sent.")
    download_model(args.model_dir)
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
        if r.filed_by_text:
            msg += "  (filed by its text: it's mostly text)"
        elif r.text_chars:
            msg += f"  (read {r.text_chars} characters of text)"
        if r.error:
            msg += f"  {r.error}"
        print(msg)

    run = sort_images(Path(args.source), dest, clf, opts, progress=None if args.quiet else show)
    print("\nSummary" + (" (dry run, nothing changed)" if args.dry_run else f" (run {run.run_id})"))
    for cat, n in run.counts().items():
        print(f"  {cat:<14} {n}")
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
                       by_month=args.by_month, ocr=not args.no_ocr, ocr_all=args.ocr_all)
    try:
        watcher = Watcher(sources, dest, clf, opts, settle=args.settle)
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

    matches, maybe = [], []
    clip = None if args.text_only else LazyClip.create(args.model_dir)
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

    sub.add_parser("setup", help="download the AI model once").set_defaults(fn=_cmd_setup)
    sub.add_parser("privacy-check", help="prove the network is blocked").set_defaults(
        fn=_cmd_privacy_check
    )

    s = sub.add_parser("sort", help="sort images into category folders")
    s.add_argument("source")
    s.add_argument("dest")
    s.add_argument("--move", action="store_true", help="move instead of copy (default: copy)")
    s.add_argument("--dry-run", action="store_true", help="show what would happen")
    s.add_argument("--min-confidence", type=float, default=0.35,
                   help="below this, images go to _Review (default 0.35)")
    s.add_argument("--by-month", action="store_true", help="Category/Year/Month folders")
    s.add_argument("--categories", help="JSON file with your own categories")
    s.add_argument("--no-recursive", action="store_true", help="don't look in subfolders")
    s.add_argument("--no-ocr", action="store_true", help="don't read text from documents")
    s.add_argument("--ocr-all", action="store_true",
                   help="read text from every photo, not only documents and screenshots")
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
    w.add_argument("--min-confidence", type=float, default=0.35)
    w.add_argument("--by-month", action="store_true")
    w.add_argument("--categories", help="JSON file with your own categories")
    w.add_argument("--no-ocr", action="store_true")
    w.add_argument("--ocr-all", action="store_true")
    w.add_argument("--once", action="store_true", help="check once and exit (for schedulers)")
    w.set_defaults(fn=_cmd_watch)

    u = sub.add_parser("undo", help="undo the last sort into DEST")
    u.add_argument("dest")
    u.set_defaults(fn=_cmd_undo)

    d = sub.add_parser("duplicates", help="find exact copies and similar shots")
    d.add_argument("dest")
    d.add_argument("--threshold", type=float, default=0.86,
                   help="how alike 'similar shots' must be, 0-1 (default 0.86)")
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
