# Using LocalSort

What each part of the app does, how well it was measured to work, and the matching commands.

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

### Going back

**Back**, at the top left, returns to the screen you were on before, as you left it:
the same place in the list, the same ticked photos, the same search. Alt+← and the
back button on a mouse do the same. If a photo is open, they close it first.

Quick check carries on with the group you had open, and **Previous group** returns to
one you skipped.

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

- **Text or file name:** the words appear in the photo's text (see the next part),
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
