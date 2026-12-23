# Privacy and the locked folder

What LocalSort does to keep your photos on your computer, and what it can't protect.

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
