# Other people's work in LocalSort

LocalSort's own code is under the [MIT licence](LICENSE). It is built with parts
that keep their own licences. The installers contain the full texts, in the
`licenses` folder next to the app's files.

## The installers contain GPL parts

| Part | In | Licence | Source code |
|---|---|---|---|
| PyQt6 and PyQt6-WebEngine (the app window) | Linux | GPL-3.0 | [PyQt6](https://pypi.org/project/PyQt6/#files), [PyQt6-WebEngine](https://pypi.org/project/PyQt6-WebEngine/#files) |
| x265 (comes with the HEIC photo reader) | Windows, Linux | GPL-2.0 or later | [x265](https://github.com/Multicorewareinc/x265) |
| libheif, libde265 (HEIC photos) | Windows, Linux | LGPL-3.0 | [libheif](https://github.com/strukturag/libheif), [libde265](https://github.com/strukturag/libde265) |
| Qt 6 (the app window) | Linux | LGPL-3.0 | [Qt](https://download.qt.io/archive/qt/) |

So if you pass on a finished **installer**, the GPL's terms apply to it as a
whole: whoever gets it must also be able to get the source code. LocalSort's is
at <https://github.com/smit-chavda6/localsort>. Using LocalSort's own **code**
without these parts only needs the MIT licence.

## Other main parts

| Part | Licence |
|---|---|
| ONNX Runtime, pyclipper, QtPy, Svelte | MIT |
| NumPy, pywebview, Shapely, pillow-heif (its own code) | BSD |
| Pillow | MIT-CMU |
| RapidOCR and its text models, OpenCV, tokenizers | Apache-2.0 |
| cryptography | Apache-2.0 or BSD |
| Familjen Grotesk, Mukta and Mukta Vaani (fonts) | SIL Open Font License |
| Python | PSF |

## AI models

| Model | Used for | Licence |
|---|---|---|
| SigLIP, by Google | sorting and search | Apache-2.0 |
| YuNet, by Shiqi Yu, from OpenCV Zoo | finding faces, best shot | MIT |
| OCEC, by Katsuya Hyodo | open or closed eyes, for the best shot | MIT |
| SFace, from OpenCV Zoo | grouping faces; downloaded when you ask for it | Apache-2.0 |
| Smaug-AI-Image-Detector, by Abacus.AI ([smaller build](https://huggingface.co/21amd21/smaug-ai-image-detector-web)) | "Made with AI?"; downloaded when you ask for it | Apache-2.0 |

## Data

| Data | From | Terms |
|---|---|---|
| Towns | [GeoNames](https://www.geonames.org), repacked | CC BY 4.0 |
| World map | [Natural Earth](https://www.naturalearthdata.com) | public domain |
| `tuning.npz`, `ordinary.npz` | learned from public photo sets, listed in `localsort/data/SOURCES.txt` | some of those sets allow only research or non-commercial use: check their terms before selling LocalSort |
| Photos on the website | [DOCCI](https://google.github.io/docci/) | CC BY 4.0 |
