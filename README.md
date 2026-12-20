# LocalSort: private, offline photo sorter

LocalSort looks at your images with an AI model that runs **on your own computer**
and sorts them into folders like this:

```
Sorted/
├── People/2024/...
├── Food/2023/...
├── Documents/2024/receipt.jpg
├── Screenshots/2024/...
├── Nature/  Pets/  Travel/
└── _Review/          <- images the model wasn't sure about, for you to check
```

## Your data stays on your device

| Promise | How it is enforced |
|---|---|
| Images are never uploaded | The AI model runs locally with ONNX Runtime on your CPU. There is no server and no account. |
| Nothing can leak by accident | While sorting, a **privacy guard** blocks every network connection and DNS lookup from the app, including to `localhost` (where a proxy could relay data out). Proxy settings are ignored. A bug or a third-party library can't phone home. |
| You can check it yourself | `localsort privacy-check` tries to reach the internet with the guard on and shows that every attempt is blocked. |
| No tracking | No analytics, telemetry or crash reporting. ML-library telemetry is switched off too. |
| Results stay with your photos | Tags, confidence scores and your review choices live in a SQLite file inside your destination folder (`Sorted/.localsort/index.sqlite`). It also stores each photo's AI fingerprint (512 numbers used for learning), which can't be turned back into the photo. |
| Text read from photos stays local | OCR runs on your computer with its built-in models; the text is kept only in the local index. |
| The review screen is private too | It runs on `127.0.0.1` behind a secret link, loads nothing from the internet, and refuses requests from other websites. |
| The model can't be swapped | Model files are pinned to an exact version and SHA-256 checksum; a changed file is refused. |

The **only** time LocalSort uses the internet is `localsort setup`, which
downloads the open-source CLIP model (~150 MB) once from Hugging Face. It only
downloads; it sends nothing about you or your images. After that you can
unplug the internet for good.

## Install

Requires Python 3.10 or newer.

```bash
pip install .
```

```bash
localsort setup
```

For iPhone HEIC photos, also run `pip install ".[heic]"`.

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

## Review screen

Check what LocalSort decided, and fix its mistakes:

```bash
localsort review ~/Pictures/Sorted
```

This opens a page in your browser showing the least certain photos first. For
each photo you can:

- **Confirm** it (or press <kbd>Enter</kbd>) when the folder is right.
- **Pick a suggestion** (or press <kbd>1</kbd>–<kbd>3</kbd>) to move it to
  another folder. The file really moves on disk, keeping its year folder.
- **Move to…** any folder, or create a new one.

**It learns from you.** Every photo you confirm or move becomes an example.
When a later photo is nearly identical to one of them (an edited copy, a burst
shot, a re-save), it goes where you put the original, and the sort output says
`(learned from your reviews)`. Unrelated photos are not affected.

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
- **Forgiving search:** case, accents, punctuation and spaces are ignored, so
  `grocery mart` finds "GROCERYMART". All words must appear somewhere in the
  photo's text, file name or folder.
- **Private:** the OCR engine ([RapidOCR](https://github.com/RapidAI/RapidOCR),
  Apache-2.0) ships with its models inside the package, so nothing is
  downloaded, and it runs with the network blocked. The text is stored only in
  your library's local index. Text from IDs, tickets and bank cards is
  sensitive: it never leaves that file. To skip reading text, sort with
  `--no-ocr`.

## Clean up: duplicates, blurry photos, trash

The review screen has a **Clean up** section:

- **Duplicates** groups exact copies and similar shots (bursts, edits,
  re-saved or resized copies, a shaky version of a good photo). LocalSort
  suggests the best one to keep: most pixels, then not blurry, then the
  higher-quality file. Change the choice with the Keep / Remove buttons. If
  the photos aren't really duplicates, click **Not duplicates** and they won't
  be flagged again.
- **Blurry** lists photos that look out of focus or shaky, blurriest first.
  **Keep** the ones you like and they won't be flagged again.
- **Trash** holds everything you removed. **Restore** puts a photo back where it
  was.

**Nothing is ever deleted by accident.** Removed photos move to `_Trash` inside
your sorted folder. They're only deleted when you run:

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
- **Similar shots:** the AI fingerprints are at least 0.86 alike. In testing,
  burst shots, edits, re-saves and a shaky copy scored 0.91 to 0.98, and
  unrelated photos at most 0.62. Change it with `--threshold`.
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

A category scores as its best-matching description, so add a few specific ones.

## How it works

1. The CLIP model turns each image and each category description into a vector.
2. The image goes to the category whose description is closest.
3. The date comes from the photo's EXIF data, or else the file date.
4. The file is copied (or moved) to `Category/Year/` and recorded in the local index.

## Tests

```bash
python -m pytest -q
```

## Roadmap

Built so far: auto-categorization, smart folders, local-only mode, review
screen that learns from corrections, duplicate and blur detection with a
recoverable trash, on-device OCR with text search, search by what's in the
picture. Next, in order: watch folders, a locked folder for
sensitive images, and on-device face grouping. A cloud mode, if ever added,
will be opt-in per folder and off by default.
