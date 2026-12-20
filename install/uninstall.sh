#!/bin/sh
# Removes the LocalSort app and its shortcuts. Never touches your photos or
# your sorted library folders.
set -eu
HOME_DIR="${LOCALSORT_HOME:-$HOME/.localsort}"

printf 'This removes the LocalSort app and its shortcuts.\n'
printf 'Your photos and sorted folders are NOT touched.\n'
printf 'Continue? (y/N): '
read -r answer
case "$answer" in y|Y|yes|YES) ;; *) echo "Nothing removed."; exit 0 ;; esac

rm -rf "$HOME_DIR/app"
rm -f "$HOME/.local/bin/localsort" "$HOME/Desktop/LocalSort.command" \
      "$HOME/.local/share/applications/localsort.desktop" "$HOME/Desktop/LocalSort.desktop"
if command -v xdg-user-dir >/dev/null 2>&1; then rm -f "$(xdg-user-dir DESKTOP)/LocalSort.desktop"; fi

printf 'Also delete the downloaded AI models (~190 MB) and your saved folder choices? (y/N): '
read -r answer
case "$answer" in
  y|Y|yes|YES) rm -rf "$HOME_DIR/models" "$HOME_DIR/config.json"; echo "Deleted." ;;
esac
echo "LocalSort is uninstalled. Your sorted library folders are still where they were;"
echo "each has a .localsort folder with LocalSort's notes about it, which you can delete."
