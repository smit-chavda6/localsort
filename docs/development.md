# Working on LocalSort

## Install by hand

Requires Python 3.10 or newer:

```bash
pip install ".[heic]"
```

```bash
localsort setup
```

## Working on the review screen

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

## Releases

New releases are automatic: raise `version` in `pyproject.toml` and push to
`main`. GitHub Actions builds and tests both installers, then publishes them
as release `v<version>`. How they're built: `.github/workflows/installers.yml`
(PyInstaller, Inno Setup on Windows, appimagetool on Linux).

The file names end with the version, like `LocalSort-Setup-0.21.2.exe`. The website and
the README link to exact files, so once a release is out, run
`python packaging/after_release.py <version> <Windows MB> <Linux MB>` and push.

A test build without a release is in the artifacts of an **Actions → Installers** run.
Each download has a `.sha256` file to check it.

## Tests

```bash
python -m pytest -q
```
