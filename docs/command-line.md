# LocalSort from the command line

For Mac, for scripts, or if you like a terminal. The Windows and Linux downloads don't need any of this.

## Install with Python

1. **Get LocalSort:** on the GitHub page, click **Code → Download ZIP**, then
   unzip it (for example into Downloads).
2. **You need Python 3.10 or newer.** The installer checks and tells you how
   to get it if it's missing:
   - **Windows:** `winget install Python.Python.3.12`, or python.org. Tick
     "Add python.exe to PATH".
   - **Mac:** python.org.
   - **Linux:** usually already installed.
3. **Run the installer:**
   - **Windows:** open the unzipped folder, then `install`, and double-click
     **install.bat**.
   - **Mac or Linux:** open Terminal and run the command below (adjust the
     folder name if yours is different).

   ```bash
   sh ~/Downloads/localsort-main/install/install.sh
   ```

   It installs LocalSort into its own folder (`~/.localsort/app`), so nothing
   else on your computer changes. It downloads the AI models once (about
   420 MB, plus a few hundred MB of Python packages) and puts a **LocalSort**
   shortcut on your Desktop. iPhone photos (HEIC) are supported.
4. **Double-click LocalSort.** It opens in its own window; no terminal. The
   first time, choose the folders with your photos and where the sorted
   library should go (copy or move, watch for new photos, faces on or off),
   then click **Start sorting**. You see the progress, then the review screen.

To uninstall, run `install/uninstall.bat` (Windows) or
`sh install/uninstall.sh` (Mac/Linux). It removes the app and its shortcuts,
never your photos.

## Use

Preview first (changes nothing):

```bash
localsort sort ~/Pictures/Inbox ~/Pictures/Sorted --dry-run
```

Sort for real. Originals are **copied** by default, so nothing is lost:

```bash
localsort sort ~/Pictures/Inbox ~/Pictures/Sorted
```

Changed your mind? Undo the last run (copies you edited since are kept):

```bash
localsort undo ~/Pictures/Sorted
```

Options:

- `--move`: move files instead of copying.
- `--by-month`: `Category/2024/07/` instead of `Category/2024/`.
- `--min-confidence 0.5`: be stricter; anything less certain goes to `_Review`.
- `--categories my.json`: use your own categories (see below).

Running the same folder again skips images already sorted (matched by content
hash), so duplicates aren't created.

## Export as ZIP

Save a folder, a year, a person or a search as a ZIP, for example to share or
back up:

```bash
localsort export ~/Pictures/Sorted ~/Desktop/food.zip --folder Food
```

```bash
localsort export ~/Pictures/Sorted ~/Desktop/amira-2024.zip --person Amira --year 2024
```

Or click **Export ZIP** on a folder, person, search or All photos in the
review screen. It shows what will be included first, then saves where
you choose. The ZIP mirrors your library (`Food/2024/photo.jpg`).

- **Your location is removed by default.** Phone photos usually record where
  they were taken, often your home. For JPEGs only that bit of the file's
  header is removed; the picture itself isn't re-saved, so it stays
  byte-for-byte identical. The date and camera details are kept. PNGs are
  re-saved losslessly, with identical pixels. Other formats with a location
  (HEIC, WebP, TIFF) can't be cleaned without re-saving, so they're left out
  and you're told. Add `--keep-location` (or tick the box) to keep
  everything as is.
- Your library itself is never changed. Only the exported copies are cleaned.
- **Locked photos are never exported.** A normal ZIP would undo their
  encryption.
- Nothing is uploaded. Syncing to Google Drive or Dropbox is deliberately not
  built in; you decide where a ZIP goes.

## Watch folders: sort new photos automatically

Leave LocalSort running and it sorts photos as they arrive:

```bash
localsort watch ~/Downloads ~/Pictures/Sorted
```

List several folders to watch, then the library folder last:

```bash
localsort watch ~/Downloads ~/Desktop/Screenshots ~/Pictures/Sorted
```

**Camera roll:** LocalSort runs on your computer, so point it at the folder
your phone's photos sync to, for example iCloud Photos, Google Photos (Drive
for desktop) or OneDrive's Camera Roll folder.

- **Never touches half-finished files.** A file is sorted only once it has
  stopped changing for a few seconds. Downloads in progress (`.part`,
  `.crdownload`) and empty placeholder files are ignored.
- **Copies by default**, so originals stay where they are. Add `--move` to
  empty the watched folder instead. Photos already in the library are skipped.
- **Remembers what it handled**, even across restarts, so it doesn't re-read
  your folders every time. A damaged file isn't retried until it changes.
- Everything else works the same: categories, your corrections, reading text,
  the privacy guard.
- If the app is open, new photos appear in it by themselves.

Options: `--interval 10` (seconds between checks), `--settle 5` (how long a
file must stay unchanged), `--once` (check once and exit, for schedulers), plus
the sorting options (`--by-month`, `--min-confidence`, `--categories`,
`--no-ocr`). `localsort undo` reverses the most recent batch.

### Start it automatically when you log in

First find where `localsort` is installed: run `which localsort` on Mac or
Linux, or `where localsort` on Windows. Use that full path below.

**Windows** (Task Scheduler), in Command Prompt:

```bash
schtasks /Create /SC ONLOGON /TN "LocalSort watch" /TR "C:\path\to\localsort.exe watch C:\Users\you\Downloads C:\Users\you\Pictures\Sorted"
```

**Mac:** save this as `~/Library/LaunchAgents/local.localsort.watch.plist`
(with your own paths), then log out and back in:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>local.localsort.watch</string>
  <key>ProgramArguments</key><array>
    <string>/path/to/localsort</string><string>watch</string>
    <string>/Users/you/Downloads</string><string>/Users/you/Pictures/Sorted</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
</dict></plist>
```

**Linux** (systemd): save this as `~/.config/systemd/user/localsort-watch.service`:

```ini
[Unit]
Description=LocalSort watch folders

[Service]
ExecStart=/path/to/localsort watch %h/Downloads %h/Pictures/Sorted
Restart=on-failure

[Install]
WantedBy=default.target
```

Then turn it on:

```bash
systemctl --user enable --now localsort-watch
```

## Your own categories

No training needed: describe each folder in plain words. See
`categories.example.json`:

```json
{
  "Receipts": ["a photo of a shopping receipt", "a printed bill with prices"],
  "Cars": ["a photo of a car", "a red car on a road"]
}
```

Use `"Main/Sub"` names for subfolders, for example `"Travel/Road trips"`.
A category scores as its best-matching description, so add a few specific ones.

You can also make a folder in the review screen (**Another folder…**, then
type its name; `Travel/Road trips` for a subfolder). LocalSort remembers it for that library
and files photos like it there in later sorts.

**New folders:** to keep only the built-in folders, sort with
`--no-new-folders`.
