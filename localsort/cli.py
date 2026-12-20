"""Command line interface.

    localsort setup                      # one-time model download (only online step)
    localsort sort ~/Pictures/Inbox ~/Pictures/Sorted [--move] [--dry-run]
    localsort undo ~/Pictures/Sorted
    localsort review ~/Pictures/Sorted   # check and correct categories in your browser
    localsort duplicates ~/Pictures/Sorted
    localsort blurry ~/Pictures/Sorted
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
    )
    dest = Path(args.dest)

    def show(r):
        rel = r.dest.relative_to(dest.resolve()) if r.dest and r.dest.is_relative_to(dest.resolve()) else r.dest
        msg = f"{r.confidence:5.0%}  {r.source.name}  ->  {rel}  [{r.action}]"
        if r.learned:
            msg += "  (learned from your reviews)"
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


def _cmd_undo(args) -> int:
    privacy.enable_offline_mode()
    from .organizer import undo_last

    restored, skipped = undo_last(Path(args.dest))
    print(f"Undid last run: {restored} files restored, {skipped} skipped.")
    return 0


def _lazy_embedder(model_dir):
    """Returns embed(img), loading the model on first use; None if it isn't installed."""
    import threading

    from .model import default_model_dir

    if not (Path(model_dir or default_model_dir()) / "tokenizer.json").is_file():
        return None
    lock = threading.Lock()
    cache = {}

    def embed(img):
        with lock:
            if "clf" not in cache:
                from .model import ClipClassifier

                cache["clf"] = ClipClassifier({"_": ["a photo"]}, model_dir)
        return cache["clf"].embed_images([img])[0]

    return embed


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


def _cmd_review(args) -> int:
    privacy.enable_offline_mode()  # the page is served locally; nothing goes out
    from .categories import load_categories
    from .review_server import ReviewApp, run

    index = _open_library(args.dest)
    if index is None:
        return 2
    _scan(index, args.model_dir)
    index.db.close()
    app = ReviewApp(Path(args.dest), list(load_categories(args.categories)),
                    _lazy_embedder(args.model_dir))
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
    s.add_argument("-q", "--quiet", action="store_true")
    s.set_defaults(fn=_cmd_sort)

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
