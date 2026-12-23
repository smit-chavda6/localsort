# Microsoft Store listing

Everything to copy into Partner Center, in the order it asks. The package comes
from the Installers workflow: open the newest run on GitHub, and download
**store-package** (it appears once `packaging/windows/store.json` is filled in).

## Availability

- Markets: all
- Price: free, no trial
- Visibility: public

## Properties

- Category: **Photo & video**
- Does it access, collect or transmit personal information? **Yes** (it opens your
  photos on the computer; it sends nothing)
- Privacy policy: `https://localsort.vercel.app/privacy`
- Website: `https://localsort.vercel.app`
- Support contact: `https://github.com/smit-chavda6/localsort/issues`
- System requirements: 64-bit (x64) processor. Memory: 4 GB minimum, 8 GB recommended.

## Age ratings

Answer the questions truthfully. For LocalSort: a utility, not a game; no violence, sex, drugs
or gambling; people can't talk or share with each other in it; it doesn't share
location; it sells nothing; it isn't a web browser.

## Packages

Upload `LocalSort-Store.msix` (unzip the download first). Device family: Windows
10/11 Desktop only.

## Store listing: English (United States)

**Description**

```
LocalSort sorts your photos into folders without uploading them. It looks at each photo and files it: pets, food, travel, documents, screenshots and more. The AI runs on your own computer, so your photos never leave it.

It needs Microsoft Edge WebView2, which is already part of Windows 11 and most Windows 10 computers.

WHAT IT DOES
- Files photos into 13 main folders with about 60 subfolders, and makes a new folder when a photo fits none of them.
- Shows how sure it is. Photos it can't place wait for you in Unsure.
- Offers the three best folders for every photo, and learns your own folders from the ones you check.
- Shows a photo in two folders when both fit, without a second copy.
- Finds photos by words, such as "a cat in a box", and by the text inside them.
- Shows your photos on an offline map and a timeline.
- Finds copies, near-identical shots and blurry photos. Nothing is removed until you say so.
- Keeps IDs and private photos in a locked folder, encrypted with your passphrase.
- Groups photos of the same person, if you turn that on.
- Checks whether a picture is likely made with AI. This is a guess, not proof.
- Opens iPhone photos (HEIC).

PRIVATE
There's no account, no tracking and no server. LocalSort works without an internet connection and blocks its own internet access while it runs. The source code is public.

HOW WELL IT SORTS
In our test with 646 varied photos, 78 of every 100 went into the right subfolder, 15 into a wrong one, and 7 were left in Unsure. Your own photos may do better or worse. LocalSort can copy your photos and leave the originals alone, or move them. Keep a backup, as you always should.

Photos in the screenshots: DOCCI by Yasumasa Onoe and others, CC BY 4.0, cropped. Dates and places are made up.
```

**Short description**

```
Sorts your photos into folders on your own computer. No account, no uploads.
```

**Product features** (one per line)

```
Sorts photos into folders by what's in them
Works offline: photos never leave your computer
Search by words, such as "a cat in a box"
Offline map and timeline
Finds duplicates and blurry photos
Locked folder with encryption
Opens iPhone HEIC photos
```

**Search terms** (up to 7)

```
photo organizer
photo sorter
offline
private
duplicate photos
image search
AI photos
```

**Copyright:** `Copyright (c) 2026 Smit Chavda`

**Additional licence terms**

```
LocalSort's own code is under the MIT licence. The app also contains other people's work under their own licences, including the GPL and LGPL. See https://github.com/smit-chavda6/localsort/blob/main/THIRD_PARTY.md
```

**Screenshots** (`store/screenshots`, in this order) and captions

1. `1-home.png`: Your photos in folders, sorted on your own computer
2. `2-view.png`: See how sure it is, and fix a mistake with one key
3. `3-search.png`: Find a photo by describing it
4. `4-map.png`: See where photos were taken, offline
5. `5-time.png`: Go back month by month
6. `6-dups.png`: Clear out copies safely

**Store logos**

- 9:16 Poster art: `store/poster-1440x2160.png`
- 1:1 Box art: `store/box-2160x2160.png`
- 1:1 App tile icon, 300 x 300: `store/logo-300.png`
- 1:1, 150 x 150: `store/logo-150.png`
- 1:1, 71 x 71: `store/logo-71.png`

## Submission options

**Why the app needs `runFullTrust`**

```
LocalSort is a desktop (Win32) app packaged as MSIX. It needs full trust to read photos in the folders the user picks, and to copy or move them into the user's sorted library.
```

**Notes for certification**

```
No account or sign-in is needed.
1. Open LocalSort and choose a folder with some photos, then a folder for the sorted library.
2. Choose "copy" and start sorting. The photos appear in folders when it finishes.
Everything works offline. LocalSort shows its screen from a local address (127.0.0.1) inside its own window; it makes no internet connections. The AI models are included in the package.
```
