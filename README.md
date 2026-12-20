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
| Results stay with your photos | Tags and confidence scores live in a SQLite file inside your destination folder (`Sorted/.localsort/index.sqlite`). |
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

Built so far: auto-categorization, smart folders, local-only mode. Next, in
order: review screen with corrections, duplicate and blur detection, on-device
OCR for documents, keyword search over tags, watch folders, a locked folder for
sensitive images, and on-device face grouping. A cloud mode, if ever added,
will be opt-in per folder and off by default.
