"""Entry point of the packaged app (Windows installer, Linux AppImage).

No arguments: open the LocalSort window. With arguments: the `localsort`
command line, e.g. `localsort-cli sort <photos> <library>`.
"""

import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    if len(sys.argv) > 1:
        from localsort.cli import main

        sys.exit(main(sys.argv[1:]))
    from localsort.desktop import run

    sys.exit(run())
