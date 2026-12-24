#!/bin/sh
# Wrap dist/LocalSort (from PyInstaller) into
# dist/LocalSort-x86_64-<version>.AppImage.
set -eu
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
DIST="${1:-$ROOT/dist}"
VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' "$ROOT/pyproject.toml")"
OUT="$DIST/LocalSort-x86_64-$VERSION.AppImage"
TOOL="${APPIMAGETOOL:-$ROOT/packaging/build/appimagetool}"
APPDIR="$ROOT/packaging/build/AppDir"
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/lib"
cp -a "$DIST/LocalSort" "$APPDIR/usr/lib/localsort"
cp "$ROOT/packaging/linux/AppRun" "$APPDIR/AppRun"
cp "$ROOT/packaging/linux/localsort.desktop" "$APPDIR/localsort.desktop"
cp "$ROOT/packaging/build/localsort.png" "$APPDIR/localsort.png"
ln -sf localsort.png "$APPDIR/.DirIcon"
if [ ! -x "$TOOL" ]; then
  curl -fsSL -o "$TOOL" \
    https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
  chmod +x "$TOOL"
fi
# Extract-and-run: works without FUSE (e.g. on build servers).
APPIMAGE_EXTRACT_AND_RUN=1 ARCH=x86_64 "$TOOL" --comp zstd "$APPDIR" "$OUT"
echo "Built $OUT"
