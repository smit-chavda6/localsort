# How LocalSort sorts

The steps behind each decision, and what was measured.

## The folders

LocalSort sorts photos into folders like this:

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

## The steps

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
