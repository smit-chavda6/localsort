#!/bin/sh
# LocalSort installer for macOS and Linux.
# Installs into its own folder (~/.localsort/app), downloads the AI models once,
# and adds a LocalSort shortcut. Your photos are not touched.
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)        # the LocalSort folder you downloaded
HOME_DIR="${LOCALSORT_HOME:-$HOME/.localsort}"
APP="$HOME_DIR/app"

say() { printf '%s\n' "$*"; }
fail() { printf '\nProblem: %s\n' "$*" >&2; exit 1; }

say "Installing LocalSort (private, offline photo sorter)"
say "This needs the internet once: Python packages and the AI models are downloaded."
say "Nothing about you or your photos is sent anywhere."
say ""

[ -f "$ROOT/pyproject.toml" ] || fail "run this from inside the LocalSort folder (install/install.sh)."

# 1. Find Python 3.10 or newer.
PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3 python; do
  if command -v "$c" >/dev/null 2>&1 &&
     "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PY=$(command -v "$c"); break
  fi
done
if [ -z "$PY" ]; then
  case "$(uname -s)" in
    Darwin) fail "Python 3.10 or newer is needed. Get it from https://www.python.org/downloads/ (or: brew install python@3.12), then run this again." ;;
    *)      fail "Python 3.10 or newer is needed. On Ubuntu/Debian: sudo apt install python3 python3-venv  — then run this again." ;;
  esac
fi
say "Using $("$PY" --version 2>&1) ($PY)"

# 2. A private environment, so nothing else on your computer is changed.
if [ ! -x "$APP/bin/python" ]; then
  mkdir -p "$HOME_DIR"
  "$PY" -m venv "$APP" 2>/dev/null || {
    rm -rf "$APP"
    fail "couldn't create a Python environment. On Ubuntu/Debian run: sudo apt install python3-venv  — then run this again."
  }
fi
say "Installing LocalSort and its parts (this can take a few minutes)…"
"$APP/bin/python" -m pip install --quiet --upgrade pip
# [desktop]: LocalSort's own window. If it can't be installed on this computer,
# LocalSort opens in the web browser instead (still only on this computer).
"$APP/bin/python" -m pip install --quiet "$ROOT[heic,desktop]" \
  || "$APP/bin/python" -m pip install --quiet "$ROOT[heic]" \
  || fail "installing the Python packages failed (see the messages above)."

# 3. The AI models (~200 MB, once).
"$APP/bin/localsort" setup || fail "downloading the AI models failed. Check your internet connection and run this again."

# 4. Shortcuts.
mkdir -p "$HOME/.local/bin"
ln -sf "$APP/bin/localsort" "$HOME/.local/bin/localsort"
case "$(uname -s)" in
  Darwin)
    DESK="$HOME/Desktop"
    mkdir -p "$DESK"
    LAUNCH="$DESK/LocalSort.command"
    printf '#!/bin/sh\nexec "%s"\n' "$APP/bin/localsort-app" > "$LAUNCH"
    chmod +x "$LAUNCH"
    say ""
    say "Done! Double-click 'LocalSort' on your Desktop to start."
    say "(The first time, macOS may ask whether to open it: right-click it, choose Open.)"
    ;;
  *)
    APPS="$HOME/.local/share/applications"
    mkdir -p "$APPS"
    ENTRY="$APPS/localsort.desktop"
    cat > "$ENTRY" <<DESKTOP
[Desktop Entry]
Type=Application
Name=LocalSort
Comment=Private, offline photo sorter
Exec="$APP/bin/localsort-app"
Terminal=false
Categories=Graphics;Photography;
DESKTOP
    chmod +x "$ENTRY"
    DESK=$(command -v xdg-user-dir >/dev/null 2>&1 && xdg-user-dir DESKTOP || echo "$HOME/Desktop")
    if [ -d "$DESK" ]; then
      cp "$ENTRY" "$DESK/LocalSort.desktop"
      chmod +x "$DESK/LocalSort.desktop"
      command -v gio >/dev/null 2>&1 && gio set "$DESK/LocalSort.desktop" metadata::trusted true 2>/dev/null || true
    fi
    say ""
    say "Done! Open 'LocalSort' from your applications menu or Desktop."
    ;;
esac
say "From a terminal you can also run: localsort app   (or: localsort start)"
say "(If 'localsort' isn't found, open a new terminal, or use: $APP/bin/localsort)"
