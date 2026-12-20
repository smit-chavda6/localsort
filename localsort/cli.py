"""Command line interface.

    localsort setup                      # one-time model download (only online step)
    localsort sort ~/Pictures/Inbox ~/Pictures/Sorted [--move] [--dry-run]
    localsort undo ~/Pictures/Sorted
    localsort review ~/Pictures/Sorted   # check and correct categories in your browser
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


def _cmd_review(args) -> int:
    privacy.enable_offline_mode()  # the page is served locally; nothing goes out
    import threading

    from .categories import load_categories
    from .review_server import ReviewApp, run

    model_dir = args.model_dir
    lock = threading.Lock()
    cache = {}

    def embedder(img):
        # Loaded only if needed: for images sorted before fingerprints were stored.
        with lock:
            if "clf" not in cache:
                from .model import ClipClassifier

                cache["clf"] = ClipClassifier({"_": ["a photo"]}, model_dir)
        return cache["clf"].embed_images([img])[0]

    try:
        app = ReviewApp(Path(args.dest), list(load_categories(args.categories)), embedder)
    except FileNotFoundError as e:
        print(e, file=sys.stderr)
        return 2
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
