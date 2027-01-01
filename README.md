# <img src="website/public/logo.svg" alt="" width="34" height="32"> LocalSort

**Sorts your photos into folders on your own computer. Nothing is uploaded.**

LocalSort looks at each photo and files it: beaches with beaches, receipts with receipts. The AI runs on your computer, so it works without the internet. Free, for Windows and Linux.

<a href="https://github.com/smit-chavda6/localsort/releases/download/v0.21.2/LocalSort-Setup-0.21.2.exe"><img src="docs/images/windows.svg" alt="Download for Windows" height="50"></a>&nbsp;
<a href="https://github.com/smit-chavda6/localsort/releases/download/v0.21.2/LocalSort-x86_64-0.21.2.AppImage"><img src="docs/images/linux.svg" alt="Download for Linux" height="50"></a>

[Microsoft Store](https://apps.microsoft.com/detail/9P4W172DMLDB) &nbsp; [Website](https://localsort.vercel.app) &nbsp; [Install help with pictures](https://localsort.vercel.app/help) &nbsp; [What's new](https://localsort.vercel.app/new)

<a href="https://localsort.vercel.app/#tour"><img src="docs/images/demo.webp" alt="LocalSort sorting 209 photos from one folder into 18 folders, then showing the Animals folder" width="100%"></a>

*209 sample photos, sped up: this took about a minute on a 4-core computer. [Watch the whole video](https://localsort.vercel.app/#tour) (33 seconds).*

## What it does

<table>
  <tr>
    <td width="50%" valign="top"><img src="website/public/shots/search-1280.webp" alt="Search results for: a cat in a box"><br><b>Finds a photo from a description</b><br>Type "a cat in a box", in English, Hindi or Gujarati. It also finds text inside photos.</td>
    <td width="50%" valign="top"><img src="website/public/shots/trips-1280.webp" alt="Trips, each with four photos, a place and dates"><br><b>Puts trips together</b><br>By date and place. Watch one as a slideshow, or save it as a photo book to print.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="website/public/shots/dups-1280.webp" alt="Four shots of the same moment, with the sharpest marked to keep"><br><b>Suggests the best shot</b><br>Of ten photos of one moment, the sharpest with open eyes. It also finds copies and blurry photos.</td>
    <td width="50%" valign="top"><img src="website/public/shots/hide-1280.webp" alt="A made-up parcel label with the address covered by a black box"><br><b>Hides private details</b><br>Cover a face, address or ID number before you share a photo. The original is kept.</td>
  </tr>
</table>

It also has:

- a map and a timeline that work offline
- a locked folder that encrypts IDs and private photos
- face grouping, off until you turn it on
- learning from your corrections, and from folders you sorted before
- a check for pictures that are likely made with AI
- sorting of new photos as they arrive

[Everything it can do](docs/using-the-app.md)

## Your photos stay with you

- There's no account, no server and no tracking.
- LocalSort blocks its own internet access while it runs, so a bug can't leak a photo.
- It goes online only when you press a button: to download face grouping or the AI-picture check, or to ask for the newest version number. None of these send anything about you or your photos.
- Everything it learns about your photos stays in a file next to them.

Try it: turn off your Wi-Fi and sort some photos. [How the privacy works, and its limits](docs/privacy.md)

## How often it's right

Measured on 646 varied photos it hadn't been tuned on:

| Right subfolder | Wrong subfolder | Left for you in Unsure |
|:---:|:---:|:---:|
| **78%** | 15% | 7% |

Your own photos may do better or worse. One key fixes a photo, and LocalSort learns from it. [How it decides](docs/how-it-works.md)

## Install

**Windows 10 and 11:** open the installer you downloaded, `LocalSort-Setup-<version>.exe`. If Windows says it protected your PC, choose **More info**, then **Run anyway**: the installer isn't signed yet. [See it in pictures](https://localsort.vercel.app/help#blue)

Or get it from the [Microsoft Store](https://apps.microsoft.com/detail/9P4W172DMLDB): no warning, and it updates by itself, but it can be a few versions behind.

**Linux:** allow the AppImage to run as a program in its properties, then double-click it.

**Mac:** there's no download, but you can [install it with Python](docs/command-line.md#install-with-python).

LocalSort is still an early version, so keep a backup of your photos.

## For developers

LocalSort is written in Python, with a Svelte and TypeScript interface. The AI models run on ONNX Runtime.

- [Use it from the command line](docs/command-line.md)
- [Build and change it](docs/development.md)

Found a problem? [Open an issue](https://github.com/smit-chavda6/localsort/issues).

## Licence

LocalSort's own code is under the [MIT licence](LICENSE). The installers also contain other people's work under their own licences, including GPL parts, which set terms for passing the installers on: see [THIRD_PARTY.md](THIRD_PARTY.md).

The photos in the pictures are from [DOCCI](https://google.github.io/docci/) by Yasumasa Onoe and others, used under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), cropped and made smaller. Dates, places and names are made up.
