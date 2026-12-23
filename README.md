# LocalSort: private, offline photo sorter

LocalSort looks at your images with an AI model that runs **on your own computer**
and sorts them into folders like this:

```
Sorted/
├── People/
│   ├── Selfies/2024/...
│   └── Groups/2023/...
├── Travel/
│   ├── Beaches/2024/...
│   └── Amusement parks/2024/...   <- made by LocalSort for photos that fit no folder
├── Food/  Documents/  Screenshots/  Nature/  Pets/  Animals/  ...
├── Musical instruments/2024/...   <- also made by LocalSort
└── _Review/          <- images the model wasn't sure about, for you to check
```

There are 13 main folders with about 60 subfolders. When a photo clearly fits
none of them, LocalSort creates a fitting folder (from about 60 more everyday
subjects, like Nature/Snow, Shoes or Schools), files it there, and remembers the
folder: later photos of the same kind go straight in. In the review screen, new
folders carry a small **new** mark.

## Your data stays on your device

| Promise | How it is enforced |
|---|---|
| Images are never uploaded | The AI model runs locally with ONNX Runtime on your CPU. There is no server and no account. |
| Nothing can leak by accident | While sorting, a **privacy guard** blocks every network connection and DNS lookup from the app, including to `localhost` (where a proxy could relay data out). Proxy settings are ignored. A bug or a third-party library can't phone home. |
| You can check it yourself | `localsort privacy-check` tries to reach the internet with the guard on and shows that every attempt is blocked. |
| No tracking | No analytics, telemetry or crash reporting. ML-library telemetry is switched off too. |
| Results stay with your photos | Tags, confidence scores and your review choices live in a SQLite file inside your destination folder (`Sorted/.localsort/index.sqlite`). It also stores each photo's AI fingerprint (768 numbers used for learning and search) and a tiny 16×16 colour summary used to spot duplicates. Neither can be turned back into the photo. |
| Text read from photos stays local | OCR runs on your computer with its built-in models; the text is kept only in the local index. |
| The review screen is private too | It runs on `127.0.0.1` behind a secret link, loads nothing from the internet, and refuses requests from other websites. |
| The model can't be swapped | Model files are pinned to an exact version and SHA-256 checksum; a changed file is refused. |

The **only** time LocalSort uses the internet is to download an open-source AI
model, once, from Hugging Face. The installed app already has the one that sorts and
searches (SigLIP, 214 MB). Two parts that not everyone uses are downloaded only
when you press their button: face grouping (39 MB) and the check for AI-made
pictures (181 MB). If you install with Python, `localsort setup` downloads them
(`--part model`, `faces` or `ai` for just one). It only downloads; it sends nothing
about you or your images. After that you can unplug the internet for good.

**Check for a new version** in Settings goes online too, only when you press it: a
separate process asks GitHub for the number of the newest release and ends. LocalSort
never checks by itself. The Microsoft Store version is updated by the Store.

## Download (Windows and Linux)

No Python, no terminal. Get the latest from the repository's **Releases**
page (or, for a test build, the **Actions → Installers** run's artifacts):

- **Windows 10/11:** `LocalSort-Setup.exe`. Open it and click through; it
  installs for your user only (no admin rights) with Start menu and Desktop
  shortcuts. Uninstall from Settings → Apps.
- **Linux:** `LocalSort-x86_64.AppImage`. Make it executable (right-click →
  Properties → Allow executing as a program, or `chmod +x`) and double-click.

Both include the AI model that sorts your photos, so they work without the
internet. Face grouping and the AI-picture check are fetched only if you ask for
them, and the app shows a button for each. Each download has a `.sha256` file to check it.

New releases are automatic: raise `version` in `pyproject.toml` and push to
`main`. GitHub Actions builds and tests both installers, then publishes them
as release `v<version>`. How they're built: `.github/workflows/installers.yml`
(PyInstaller, Inno Setup on Windows, appimagetool on Linux).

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

## The LocalSort window

Everything is a button; you never need a terminal. Each main folder has its own
colour, and that colour follows it through the whole app.

- **Home**: your library at a glance, with what needs checking or tidying up.
- **Photos** show in their true shape. Drag the size slider to see more or
  bigger ones. Click one to open it; scroll or press <kbd>+</kbd> to zoom in as
  far as the photo's own pixels, <kbd>F</kbd> for the full screen.
- **Many at once**: tick photos (Shift-click for a range, Ctrl+A for all), then
  move, confirm, lock or trash them together, or drag them onto a folder on the
  left. Everything has **Undo** (<kbd>Z</kbd>).
- **Map**: where your photos were taken, on a world map that is part of
  LocalSort. Click a pin or a place for its photos, or drag along the dates
  below to see one trip. There are no streets, and names are of the nearest
  town. Photos only appear if they say where they were taken; chat apps usually
  remove that, and so do screenshots and scans.
- **Trips**: photos taken away from home, and days with many photos, are grouped by
  date and place, such as "Goa, March 10 – 13, 2025". Give one a name, join two, hide one,
  or take photos out. The files stay in their folders.
- **Favourites**: press the heart on a photo, or <kbd>H</kbd> while it's open.
- **On this day**: Home shows photos from today's date in past years. You can
  turn it off in Settings.
- **Best shot**: several photos of one moment, side by side. LocalSort suggests the
  sharpest one where nobody's eyes are closed; you decide what goes to the trash.
- **Turn and crop**: <kbd>R</kbd> turns a photo, <kbd>C</kbd> opens the crop tool.
  The original is kept, and **Back to the original** brings it back.
- **Search with filters**: person, place, year, folder and favourites, on their own
  or with words. Typing "beach Asha 2024" fills them in by itself.
- **English, Hindi and Gujarati**: the first time and in Settings. Folder names stay as
  they are on your disk.
- **Timeline**: every month at a glance, with up to four of its photos; click one
  for its photos day by day. Documents, screenshots, blurry and unsure photos are
  counted but not shown there.
  Dates come from the photo, else from a file name like `IMG_20240312`, else
  from the file.
- **Another folder…** (<kbd>M</kbd>): type a few letters to find a folder, or a
  new name to create one.
- **Add photos**: check your photo folders now, or sort another folder once.
  LocalSort also sorts new photos in your folders by itself while it's open.
  **Stop** ends a sort at any time; what's done stays done.
- **Settings**: photo folders, copy or move, light or dark, reading text in all
  photos, face data, and where the library is.
- **Sort unchecked photos again** (in Settings): after an update that sorts
  better, moves the photos you haven't checked to better folders. It can be
  undone, and photos you checked stay where they are.
- **Learn from folders you sorted before** (in Settings): choose the folder that holds
  them. LocalSort looks at up to 60 photos in each, suggests what to learn, and you
  decide per folder. Folders that hold many kinds of photos, or one event, aren't
  suggested. Your old folders are only looked at. New photos follow your way only when
  they clearly look like yours: with 8 folders of 30 photos each, 57% of the photos that
  belonged there were filed there, and 4% of the others were too; with 12 photos in each,
  41% and 2%. **Forget** undoes it.
- **Date and place** (tick photos, or open one): set the day, shift a wrong camera clock,
  or choose a town, for many photos at once. It's saved in the library, not in the files.
- **Hide details** (<kbd>B</kbd> in a photo): cover a face, number or address before you
  share the photo. The saved picture has nothing left under the cover; the original is
  kept in the library (`.localsort/originals`). Use Solid for numbers and addresses.
- **Slideshow** and **Photo book**: a trip, your favourites or ticked photos on the full
  screen, or as a PDF to print. The PDF holds no camera notes or locations, only the date
  and place you choose to print.
- **Locked folder**: set it up with a passphrase; the recovery key is shown
  once, to write down. You can change the passphrase there too.
- **Cloud warning**: LocalSort never uploads anything, but OneDrive, Dropbox,
  Google Drive and iCloud upload whatever is in *their* folders. If you choose
  a library inside one, LocalSort says so, and it never suggests one.

The window is the computer's own web view (Edge WebView2 on Windows, Qt on
Linux) showing LocalSort's screen from this computer. If it can't open, for
example because a Linux system lacks its libraries, LocalSort opens in your
web browser instead, still only reachable from this computer. Start it from a
terminal with `localsort app` (or `localsort app --browser`).

### Working on the review screen (for developers)

The review screen is written in **Svelte 5 + TypeScript** and compiled with
**Vite** from `frontend/` into `localsort/web/`. The compiled files are
committed, so people installing LocalSort don't need Node.js. After changing
anything in `frontend/`, rebuild it:

```bash
cd frontend && npm install && npm run check && npm run build
```

Every text goes through `t("…")`, with its Hindi and Gujarati in
`src/lib/lang/`. `node lang-check.mjs` finds a missing or left-over translation
(GitHub Actions runs it too).

It uses the bundled Familjen Grotesk font (SIL Open Font License, in
`frontend/public/fonts`). It loads nothing from the internet and follows the
server's strict Content-Security-Policy: no inline scripts or style
attributes.

### Install by hand (for developers)

Requires Python 3.10 or newer:

```bash
pip install ".[heic]"
```

```bash
localsort setup
```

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

## People: group photos by face

Off until you turn it on. Find faces and group them by person:

```bash
localsort faces ~/Pictures/Sorted
```

Then open **Faces** in the app (its **Find faces** button does the same).
Click someone to:

- **Name them.** Names are searchable: typing "Amira" shows Amira's photos.
  Giving two groups the same name joins them.
- **Take out a wrong photo** with "Not this person". It won't be put back.
- **Join two groups** that are the same person ("Same person as…").

New photos join the right person when you run `localsort faces` again, or
automatically with `localsort sort --faces` or `localsort watch --faces`.

**How well it works:** I tested it on 60 real photos of 20 people from the
public LFW research set, including several similar-looking older men in suits.
It made 10 groups of exactly the right 5 photos each, mixed up nobody, split
nobody, and left the 10 people who appear only once (and 7 background faces)
ungrouped. Faces join a person when their fingerprints are at least 0.40
alike. In testing, the same person always scored 0.455 or more and different
people at most 0.347. Very small or blurry faces (under 32 pixels) are
skipped.

**Face data is biometric, so:**

- It's computed only on your computer, with OpenCV's YuNet (finds faces, MIT
  license) and SFace (recognises them, Apache-2.0) models, pinned to exact
  versions and checksums.
- It's only created when you ask (`faces`, or `--faces`).
- It's stored only in your library's index. Delete all of it, including
  names, with `localsort faces --forget`.
- Locked photos are never scanned, and locking a photo deletes its face
  data. So does emptying the trash.
- Searching a name you've given shows that person's photos, not strangers
  the picture search thinks look similar.

## Locked folder for IDs and private photos

Encrypt sensitive photos (passports, ID cards, bank letters, private photos)
with a passphrase. Set it up once:

```bash
localsort lock-setup ~/Pictures/Sorted
```

You choose a passphrase and get a **recovery key**, shown once. Write it down
or keep it in a password manager, not on this computer.

Lock photos from the review screen (**Lock**, once it's set up), or from the
command line:

```bash
localsort lock ~/Pictures/Sorted --sensitive
```

That locks everything in Documents. You can also name photos instead of using
`--sensitive`. To lock new documents automatically as they're sorted (no
passphrase needed for that):

```bash
localsort watch ~/Downloads ~/Pictures/Sorted --move --lock-sensitive
```

To see locked photos, open **Locked folder** in the app and enter your
passphrase. It locks itself again after 10 minutes without activity, or when
you click **Lock now**. From the terminal, `localsort locked` lists them and
`localsort unlock` moves them back out. Forgot the passphrase? Run
`localsort lock-passphrase --recovery`, or click **Forgot your passphrase?**, to set a new one with your recovery key.

**What it protects:**

- Each photo is encrypted with AES-256-GCM and saved under a random name in
  `_Locked/`. Its name, folder, date and the text read from it are encrypted
  too.
- The index forgets everything else about it: no name, text, date or AI
  fingerprint. Locked photos never show up in search, duplicates or the
  other views.
- Your passphrase is stretched with scrypt (about 128 MB of memory per
  guess), so guessing it is slow. Any change to a locked file is detected,
  never silently decrypted wrong.
- Locking uses a public key, so `--lock-sensitive` works without your
  passphrase stored anywhere.
- The photo is opened only in memory: never written to disk, never cached by
  the browser.
- The watcher remembers files by a fingerprint of their path, not by name.

**What it can't protect, so you know:**

- **Leftover unencrypted copies.** When locking, LocalSort overwrites the
  unencrypted file and deletes it, but SSDs and some file systems may keep old
  data. **Backups and cloud sync** (Time Machine, iCloud Drive, OneDrive,
  Dropbox) may already hold a copy if your library is in a synced or
  backed-up folder. Turn on full-disk encryption (FileVault, BitLocker, LUKS)
  for the strongest protection.
- **The original LocalSort copied from.** Sorting copies by default, so the
  original stays in your inbox or Downloads. LocalSort tells you when an
  unlocked copy or a very similar shot still exists. Use `--move` with
  `--lock-sensitive` so only the encrypted copy remains.
- **What the index still knows.** It records that a locked photo exists, and
  a fingerprint (SHA-256) of its file content. That fingerprint is how
  LocalSort avoids re-importing an unencrypted copy of the same file.
- **While it's open,** the key is in the review screen's memory.
- **If you lose both** the passphrase and the recovery key, the photos can't
  be recovered by anyone, including you.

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

## Review screen

Check what LocalSort decided, and fix its mistakes:

```bash
localsort review ~/Pictures/Sorted
```

This opens a page in your browser showing the least certain photos first. For
each photo you can:

- **Confirm** it (or press <kbd>Enter</kbd>) when the folder is right.
- **Pick a suggestion** (or press its number) to move it to
  another folder. The file really moves on disk, keeping its year folder.
- **Another folder…** moves it to any folder, or a new one.

**Quick check** is the fast way through a big pile. It shows up to 12 photos at a
time that look alike *and* went to the same folder. Click any that don't belong,
then press <kbd>Enter</kbd> once for the rest. Photos you leave out stay in
**To check**. Look-alikes LocalSort wasn't sure about are grouped too: pick a
folder once for all of them. <kbd>S</kbd> skips a group and <kbd>Z</kbd> brings the
last one back.

A **Look twice** mark means that most of a photo's closest look-alikes are in
other folders. It's a hint, not a guarantee, so do glance at every photo. On a
test set of 216 labelled photos, 188 of the 213 that were filed fell into groups.
30 of those 188 were in the wrong subfolder: 26 made up at least half of their
group, and 4 were hidden in a mostly right one. The mark caught 15 of the 30, and
also marked 10 that were right.

**It learns from you.** Every photo you confirm or move becomes an example.
When a later photo is nearly identical to one of them (an edited copy, a burst
shot, a re-save), it goes where you put the original, and the sort output says
`(learned from your reviews)`. It also learns
habits: once you've moved two photos from one folder to the same other folder,
new photos that look clearly more like those than like the ones you left go there
too. This is cautious on purpose: in a simulation it caught 6% of such photos
after two moves and 20% after three, and moved at most 1 in 100 others wrongly.

**It learns your own folders** (Settings, "Learn from the photos I check"). Once
you've checked 50 photos, they correct the score of every folder a little. A
folder you made yourself starts after 3 photos. Measured on 646 photos it had
never seen, with other photos checked first:

| Photos checked | Right subfolder | Wrong | Unsure |
|---|---|---|---|
| none | 78% | 14% | 9% |
| 100 | 80% | 13% | 8% |
| 300 | 81% | 13% | 6% |
| 646 | 84% | 11% | 6% |

It isn't free of mistakes: after 300 photos it put 22 more right and 10 that were
right before went wrong. For five made-up folders (such as one kind of dog, or
teddy bears) it found 7 to 12 of 13 other photos after three examples, and 9 or 10
of 10 after six, and put at most 3 of the 646 others there.

**Photos taken around the same time** (Settings). An unsure photo goes with the
photos taken within an hour of it, if at least three of them and at least half are
in one folder, and that folder suits it a little too. In simulated outings where 6
in 10 photos shared a subject, that settled 17% of the unsure photos, 92% of them
in a right folder. Only times stored by the camera count.

**A photo in two folders** (Settings, "Show a photo in two folders when both
fit"). When a second folder scores 25% or more, the photo is listed there too: a
bridge over a river is in Bridges and in Water. The file is saved once, in its main
folder, so you'll see the second one in LocalSort and not in your file manager. In
the test, about 1 photo in 10 got a second folder, and that one was right for about
half of them. Open a photo to take it out, or to add it to any other folder.

**Still private:** the page is served by LocalSort itself on `127.0.0.1`, so
other devices on your network can't reach it. The link contains a random
secret, so other programs and websites on your computer can't use it either.
The page loads nothing from the internet. Thumbnails are made in memory and
never written to disk.

Options: `--no-browser` prints the link instead of opening it; `--port 8765`
uses a fixed port.

## Search by what's in the picture

Type what you're looking for in plain words. LocalSort finds photos that
show it, even if nobody ever tagged or named them:

```bash
localsort search ~/Pictures/Sorted red car
```

```bash
localsort search ~/Pictures/Sorted birthday cake
```

The same search box on the review screen (press <kbd>/</kbd>) shows up to three
sections:

- **Text or file name:** the words appear in the photo's text (see OCR below),
  its file name or folder.
- **Looks like "…":** photos that show what you described.
- **Might also match:** a few weaker guesses, clearly separated, so you can
  glance at them without them cluttering the real results.

It uses the same AI model as sorting, on your computer: your words and every
photo become fingerprints, and the closest photos win. Each photo is compared
against "a photo of <your words>" *relative to* a plain "a photo", which stops
photos that are close to everything from showing up. With the sample photos,
real matches scored +0.025 to +0.07, and words that matched nothing
("sunset", "red car", "a dog") never went above +0.018. So matches need +0.02,
and "might also match" covers +0.012 to +0.02.

You can also type in Hindi or Gujarati (लाल गाड़ी, દરિયો), or their words in English
letters (samundar). LocalSort has a list of about 500 everyday words and places, finds names of
your people and places by their sound, and shows what it looked for. The list knew 73%
of the words in 8,503 Hindi photo descriptions written by other people; many of the
rest were grammar words. No such test set was found for Gujarati. A word it doesn't
know is still looked for in file names and in text.

Filler words like "a", "the" and "of" are ignored in text matching. Add
`--text-only` or `--pictures-only` to search just one way. Searching by picture
needs the model from `localsort setup`. Photos sorted before this version
already have fingerprints.

## Read and search text in photos (OCR)

LocalSort reads the text in documents, receipts, letters, tickets and
screenshots, **on your computer**, so you can find them later:

```bash
localsort search ~/Pictures/Sorted rent april
```

Or type in the search box at the top of the review screen (press <kbd>/</kbd>).
Results show where the words appear, highlighted. The **Text** button on a
photo shows everything that was read, with a **Copy** button.

- **What gets read:** while sorting, photos in Documents and Screenshots,
  unsure photos, and any photo the AI thinks *might* be a document. To read
  every photo (slower), sort with `--ocr-all` or run
  `localsort ocr ~/Pictures/Sorted --all`.
- **Receipts don't end up in Food.** A photo that turns out to be mostly text
  (at least 4 lines) is filed under Documents or Screenshots, even if the
  picture looked like something else. A sign or slogan in a holiday photo
  doesn't count. The review screen marks these "Filed by its text", and your
  own corrections always win.
- **Portraits don't end up in Documents.** Close-up head-and-shoulders photos
  can look like ID photos to the AI. A real document or screenshot always has
  text, so a photo with almost none (under 20 letters and digits) goes to the
  AI's best other guess instead, usually People. It's marked "No text, so not
  a document". On 60 real news portraits, this moved all 7 that had been
  misfiled. Real documents had 70 or more characters of text and stayed put.
  Libraries sorted with an older version can be fixed with
  `localsort recheck ~/Pictures/Sorted`. Add `--dry-run` to preview. It
  never moves photos you've reviewed.
- **Forgiving search:** case, accents, punctuation and spaces are ignored, so
  `grocery mart` finds "GROCERYMART". All words must appear somewhere in the
  photo's text, file name or folder.
- **Private:** the OCR engine ([RapidOCR](https://github.com/RapidAI/RapidOCR),
  Apache-2.0) ships with its models inside the package, so nothing is
  downloaded, and it runs with the network blocked. The text is stored only in
  your library's local index. Text from IDs, tickets and bank cards is
  sensitive: it never leaves that file. To skip reading text, sort with
  `--no-ocr`.

## Made with AI?

**Made with AI?** in the sidebar checks one picture from anywhere, or your whole
library (you can stop and go on later). An open photo has the same button. From a
terminal: `localsort ai-check picture.jpg`. It all happens on your computer, and
a picture you check there isn't added to the library.

LocalSort looks at two things:

1. **What the file says.** Many AI programs write it into the file (Content
   Credentials, or the settings used). LocalSort reads this but can't verify it,
   and most apps and websites remove it.
2. **How the picture looks**, judged by
   [Smaug-AI-Image-Detector](https://huggingface.co/abacusai/Smaug-AI-Image-Detector)
   by Abacus.AI (Apache-2.0), in a
   [smaller build](https://huggingface.co/21amd21/smaug-ai-image-detector-web) that
   runs on an ordinary processor in about 4 seconds a photo.

We tested three free detectors that run offline on the same 603 pictures: 290
real photos, and 313 made with AI (from Reddit, recent AI programs and Nano
Banana Pro).

| Detector | AI pictures caught | Real photos wrongly flagged |
|---|---|---|
| **Smaug (used here)** | 240 of 313 (77%) | 2 of 290 (0.7%) |
| [haywoodsloan](https://huggingface.co/haywoodsloan) | 68% | 5.9% |
| [Community Forensics](https://github.com/JeongsooP/Community-Forensics) | 27% | 1.7% |

It does worse on some pictures:

- The newest AI programs: it caught 23 of 50 pictures from Nano Banana Pro.
- Scanned receipts and documents: it wrongly flagged 2 of 26.
- Pictures sent through chat apps, which compress them: it caught 59%, and still
  wrongly flagged 0.7%.

So an answer is a likelihood, never proof. Don't accuse anyone because of it.
"No signs of AI" doesn't mean a picture is real. LocalSort never moves or deletes
anything because of the answer.

## Clean up: duplicates, blurry photos, trash

The review screen has a **Tidy up** section:

- **Duplicates** groups exact copies and similar shots (bursts, edits,
  re-saved or resized copies, a shaky version of a good photo). LocalSort
  suggests the best one to keep: most pixels, then not blurry, then the
  higher-quality file. Click a photo to change the choice. If
  the photos aren't really duplicates, click **Not duplicates** and they won't
  be flagged again.
- **Blurry** lists photos that look out of focus or shaky, blurriest first.
  Keep the ones you like and they won't be flagged again.
- **Trash** holds everything you removed. **Restore** puts a photo back where it
  was.

**Nothing is ever deleted by accident.** Removed photos move to `_Trash` inside
your sorted folder. They're only deleted when you click
**Empty trash…** in **Trash**, or run:

```bash
localsort empty-trash ~/Pictures/Sorted
```

It shows how many photos and how much space, and asks you to type `delete`
to confirm.

The same tools work from the command line:

```bash
localsort duplicates ~/Pictures/Sorted
```

```bash
localsort blurry ~/Pictures/Sorted
```

Add `--trash-extras` to `duplicates` to move every photo not marked "keep" to
the trash in one go (still recoverable). Libraries sorted by an older version
are analysed automatically the first time (or run `localsort scan`).

How it decides, all on your computer:

- **Exact copies:** identical file content (SHA-256).
- **Similar shots:** the AI fingerprints are at least 0.75 alike *and* the
  photos' colours and layout match closely. In testing this caught 94% of 270
  edited copies (crops, resizes, brightness, filters, re-saves) and paired none
  of 23,220 pairs of different photos. Change the first bar with `--threshold`.
- **Blurry:** how much fine detail the sharpest parts of the photo have, so a
  sharp subject on a soft background isn't flagged.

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

## How it works

1. The SigLIP model turns each image, and each folder's descriptions, into a
   fingerprint of 768 numbers.
2. Each folder scores by how well its descriptions match, corrected by what
   6,165 labelled example photos taught about the built-in folders. Only one
   small list of numbers per folder comes with LocalSort, no photos; the photo
   sets are listed in `localsort/data/SOURCES.txt`. The main folder's score is
   the total of its subfolders, so "Travel" can be clear even when it's unsure
   between Beaches and Landmarks. Below 50% sure, the photo goes to `_Review`.
3. Photos with lots of text are checked with OCR, so a receipt photographed on
   a table lands in Documents, and a close-up face doesn't.
4. If a photo fits one of LocalSort's extra subjects clearly better (by 0.015)
   than every folder it has, that folder is created. Moving to a different
   main folder only happens when the sorter was under 60% sure, and nothing is
   ever moved out of Documents or Screenshots this way.
5. Your past corrections win over all of this.
6. Photos still unsure are compared with those taken around the same time.
7. The date comes from the photo's EXIF data, or else its file name, or else the
   file date; the file
   is copied (or moved) to `Main/Sub/Year/` and recorded in the local index.

**How well it sorts,** measured on 646 varied photos that were not used to tune
it: 78% go to the right subfolder, 15% to a wrong one and 7% to `_Review`. Before
version 0.16 that was 68%, 17% and 15%. Of the photos it files, 84% are in the
right subfolder and 90% in the right main folder. On 340 photos of subjects that
only get a folder when needed (like Snow or Schools), 70% end up right. Your own
photos may do better or worse. An older figure here, 85% in the right subfolder,
came from a small, easier set with some doubtful labels.

## Tests

```bash
python -m pytest -q
```

## Roadmap

Built so far: auto-categorization, smart folders, local-only mode, review
screen that learns from corrections, duplicate and blur detection with a
recoverable trash, on-device OCR with text search, search by what's in the
picture, an offline map and timeline, watch folders, an encrypted locked folder, on-device face grouping,
ZIP export with location removal, trips, favourites, best shot, turn and crop,
search filters, Hindi and Gujarati (also in search), learning from folders you sorted
before, dates and places by hand, hiding details, slideshow and photo book. A cloud mode, if ever added,
will be opt-in per folder and off by default.

## Licence

LocalSort's own code is under the [MIT licence](LICENSE): you may use, change,
share and sell it, as long as you keep the copyright notice. There's no warranty.

The installers also contain other people's work under their own licences,
including GPL parts, which set terms for passing the installers on. See
[THIRD_PARTY.md](THIRD_PARTY.md).
