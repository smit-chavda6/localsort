"""On-device image model: SigLIP base (patch 16, 224 px), ONNX, quantized.

Chosen by measurement: on 216 real labelled photos it put 93% in the right main
folder, against 83% for the CLIP B/32 model LocalSort used before (and it beat
CLIP B/16 and the much larger CLIP L/14 too).

Runs entirely on this computer's CPU with ONNX Runtime. No image, fingerprint
or result is ever sent anywhere.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

# Model files, where they come from, and their expected SHA-256.
# `localsort setup` (or the app's first run) downloads them once and checks the
# hashes; after that LocalSort never needs the internet again.
MODEL_REPO = "Xenova/siglip-base-patch16-224"
MODEL_REVISION = "4649052661e53c7000355844105f8a1792088239"  # pinned commit
MODEL_FILES = {
    "vision_model_quantized.onnx": "onnx/vision_model_quantized.onnx",
    "text_model_quantized.onnx": "onnx/text_model_quantized.onnx",
    "tokenizer.json": "tokenizer.json",
}
MODEL_SHA256: dict[str, str] = {
    "vision_model_quantized.onnx": "ef14a954f3d57e1806666432bd9785004c1dc27100aa260eee0cb0f10a5de058",
    "text_model_quantized.onnx": "ad0329b1f35acc66d8953ff2559ce358da8eb0a7011794cf951523d63a4dbce2",
    "tokenizer.json": "4a17c975210be5ab4c36b47d8dae4eefb866dbfb1e676e394aad85dc30a3ae08",
}
# Stored next to every fingerprint: fingerprints from different models can't be
# compared, so photos fingerprinted by an older model are simply redone.
EMBED_MODEL = "siglip-base-p16-224@4649052"

IMAGE_SIZE = 224
CONTEXT_LENGTH = 64   # SigLIP was trained on text padded to exactly 64 tokens
PAD_ID = 1            # SigLIP pads with </s>
# Softmax temperature for turning similarities into confidences across folders.
# Chosen on labelled photos: higher files more photos but gets more of them wrong.
LOGIT_SCALE = 75.0


def bundled_models() -> Path | None:
    """Models shipped inside the installed app (the Windows and Linux installers
    include them, so LocalSort never needs to download anything)."""
    import sys

    base = getattr(sys, "_MEIPASS", None)
    if getattr(sys, "frozen", False) and base and (Path(base) / "models").is_dir():
        return Path(base) / "models"
    return None


def model_home() -> Path:
    if os.environ.get("LOCALSORT_HOME"):
        return Path(os.environ["LOCALSORT_HOME"]) / "models"
    return bundled_models() or Path.home() / ".localsort" / "models"


def part_home(folder: str, file: str) -> Path:
    """Where an optional part (faces, the AI check) is: inside the installed app if it
    came with it, else in your own folder, where it's downloaded when you ask for it."""
    inside = model_home() / folder
    if os.environ.get("LOCALSORT_HOME") or (inside / file).is_file():
        return inside
    return Path.home() / ".localsort" / "models" / folder


def default_model_dir() -> Path:
    return model_home() / "siglip-base-p16"


def model_installed(model_dir: Path | None = None) -> bool:
    d = Path(model_dir or default_model_dir())
    return all((d / n).is_file() for n in MODEL_FILES)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_model_dir(model_dir: Path) -> None:
    missing = [n for n in MODEL_FILES if not (model_dir / n).is_file()]
    if missing:
        raise FileNotFoundError(
            f"Model files missing in {model_dir}: {', '.join(missing)}. "
            "Open LocalSort (or run `localsort setup`) once to download them."
        )
    recorded = {}
    manifest = model_dir / "manifest.json"
    if manifest.is_file():
        recorded = json.loads(manifest.read_text()).get("sha256", {})
    for name in MODEL_FILES:
        expected = MODEL_SHA256.get(name) or recorded.get(name)
        if expected and sha256_file(model_dir / name) != expected:
            raise RuntimeError(
                f"Model file {name} does not match its expected checksum. "
                "Delete the model folder and download it again."
            )


def preprocess(img: Image.Image) -> np.ndarray:
    """SigLIP preprocessing: the whole photo resized to 224 x 224 (no cropping),
    scaled to [-1, 1]."""
    img = ImageOps.exif_transpose(img).convert("RGB").resize((IMAGE_SIZE, IMAGE_SIZE), Image.BICUBIC)
    arr = np.asarray(img, dtype=np.float32) / 255.0
    return ((arr - 0.5) / 0.5).transpose(2, 0, 1)  # CHW


def _normalize(x: np.ndarray) -> np.ndarray:
    return x / np.linalg.norm(x, axis=-1, keepdims=True).clip(min=1e-12)


def main_of(category: str) -> str:
    """'Travel/Beaches' -> 'Travel'; a flat folder name is its own main folder."""
    return category.split("/", 1)[0]


@dataclass
class Prediction:
    category: str            # "Main/Sub" (or a flat folder name)
    confidence: float        # how sure LocalSort is about the MAIN folder (0-1)
    scores: dict[str, float]  # every folder's share, summing to 1
    embedding: np.ndarray | None = None  # image fingerprint, kept locally for learning
    learned: bool = False    # True when decided by your past corrections
    best_similarity: float = 0.0  # raw similarity to the best description
    main_scores: dict[str, float] = field(default_factory=dict)


class ImageModel:
    """Fingerprints for photos and for words, from the same model."""

    def __init__(self, model_dir: Path | None = None):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.model_dir = Path(model_dir or default_model_dir())
        verify_model_dir(self.model_dir)
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        providers = ["CPUExecutionProvider"]
        self.vision = ort.InferenceSession(
            str(self.model_dir / "vision_model_quantized.onnx"), opts, providers=providers)
        self.text = ort.InferenceSession(
            str(self.model_dir / "text_model_quantized.onnx"), opts, providers=providers)
        self.tokenizer = Tokenizer.from_file(str(self.model_dir / "tokenizer.json"))
        self.tokenizer.enable_truncation(CONTEXT_LENGTH)
        self.tokenizer.enable_padding(length=CONTEXT_LENGTH, pad_id=PAD_ID, pad_token="</s>")

    @staticmethod
    def _output(session, result, *names):
        outs = [o.name for o in session.get_outputs()]
        for n in names:
            if n in outs:
                return result[outs.index(n)]
        return result[0]

    def embed_text(self, texts: list[str]) -> np.ndarray:
        enc = self.tokenizer.encode_batch([t.lower() for t in texts])
        feeds = {"input_ids": np.array([e.ids for e in enc], dtype=np.int64)}
        out = self._output(self.text, self.text.run(None, feeds), "text_embeds", "pooler_output")
        return _normalize(out.astype(np.float32))

    def embed_images(self, images: list[Image.Image]) -> np.ndarray:
        batch = np.stack([preprocess(im) for im in images]).astype(np.float32)
        out = self._output(self.vision, self.vision.run(None, {"pixel_values": batch}),
                           "image_embeds", "pooler_output")
        return _normalize(out.astype(np.float32))


PHRASES_FILE = Path(__file__).parent / "data" / "phrases.npz"
_phrases: dict[str, np.ndarray] | None = None


def known_phrases() -> dict[str, np.ndarray]:
    """Ready-made fingerprints of the built-in descriptions, so starting a sort
    doesn't spend many seconds on them. Empty if they're for another model or
    other templates (they're then computed as usual)."""
    global _phrases
    if _phrases is None:
        from .taxonomy import TEMPLATES

        _phrases = {}
        try:
            with np.load(PHRASES_FILE, allow_pickle=False) as z:
                if str(z["model"]) == EMBED_MODEL and list(z["templates"]) == TEMPLATES:
                    _phrases = dict(zip(z["texts"].tolist(), z["vectors"].astype(np.float32)))
        except (OSError, KeyError, ValueError):
            pass
    return _phrases


def builtin_descriptions(folder: str) -> list[str] | None:
    from .categories import DEFAULT_CATEGORIES
    from .discover import idea_folders

    return DEFAULT_CATEGORIES.get(folder) or idea_folders().get(folder)


TUNING_FILE = Path(__file__).parent / "data" / "tuning.npz"


@lru_cache(maxsize=1)
def known_tuning() -> tuple[np.ndarray, dict[str, np.ndarray]] | None:
    """(centre, {folder: shift}): what 6,165 labelled photos taught about the
    built-in folders. Words alone confuse look-alike folders (a coast is a Beach
    or Water?); the shift corrects a folder's score by how a photo differs from
    the average one. Folders without example photos have none and rely on words."""
    try:
        with np.load(TUNING_FILE, allow_pickle=False) as z:
            if str(z["model"]) == EMBED_MODEL:
                return z["centre"], dict(zip(z["folders"].tolist(), z["shift"].astype(np.float32)))
    except (OSError, KeyError, ValueError):
        pass
    return None


class Classifier:
    """Sorts by comparing each photo with written descriptions of folders, plus
    what labelled photos taught about the built-in ones (known_tuning).

    `categories` maps a folder ("Main/Sub" or a flat name) to its descriptions.
    A folder scores by how well its descriptions match; a main folder's confidence
    is the total of its subfolders' shares, so a main folder with several kinds
    of photo isn't penalised for being split into subfolders."""

    def __init__(self, categories: dict[str, list[str]], model_dir: Path | None = None,
                 model: ImageModel | None = None):
        from .taxonomy import phrases

        self.model = model or ImageModel(model_dir)
        self.lessons = None  # learning.Lessons from the photos you checked, or None
        self.set_categories(categories, phrases)

    def set_categories(self, categories: dict[str, list[str]], phrases=None) -> None:
        self.names, self.categories = [], {}
        self.prompt_embeds = np.zeros((0, 0), dtype=np.float32)
        self.owner = np.zeros(0, dtype=int)
        self.add_folders(categories)

    def add_folders(self, categories: dict[str, list[str]]) -> list[str]:
        """Add folders (skipping ones it has); returns the names added."""
        from .taxonomy import phrases

        ready = known_phrases() if isinstance(self.model, ImageModel) else {}
        added = [n for n in categories if n not in self.categories and categories[n]]
        rows, owner = [], []
        for name in added:
            ci = len(self.names)
            self.names.append(name)
            self.categories[name] = list(categories[name])
            for desc in categories[name]:
                e = ready.get(desc)
                if e is None:
                    e = self.model.embed_text(phrases(desc)).mean(axis=0)
                rows.append(e / max(float(np.linalg.norm(e)), 1e-12))
                owner.append(ci)
        if rows:
            new = np.stack(rows).astype(np.float32)
            self.prompt_embeds = new if not self.prompt_embeds.size else np.vstack(
                [self.prompt_embeds, new])
            self.owner = np.concatenate([self.owner, np.array(owner, dtype=int)])
        self.mains = sorted({main_of(n) for n in self.names})
        return added

    # Kept for code that only needs fingerprints.
    def embed_images(self, images):
        return self.model.embed_images(images)

    def embed_text(self, texts):
        return self.model.embed_text(texts)

    def folder_similarities(self, emb: np.ndarray) -> np.ndarray:
        """images x folders: halfway between a folder's best-matching description
        and the average of its descriptions. (Best alone lets one stray phrase
        decide; the average alone punishes folders that hold varied photos.)"""
        sims = emb @ self.prompt_embeds.T
        out = np.full((len(emb), len(self.names)), -np.inf, dtype=np.float32)
        for ci in range(len(self.names)):
            own = sims[:, self.owner == ci]
            out[:, ci] = (own.max(axis=1) + own.mean(axis=1)) / 2
        tuning = known_tuning() if isinstance(self.model, ImageModel) else None
        if tuning:
            centre, shifts = tuning
            for ci, name in enumerate(self.names):
                # Not when you gave a built-in folder your own descriptions.
                if name in shifts and self.categories[name] == builtin_descriptions(name):
                    out[:, ci] += (emb - centre) @ shifts[name]
        return out

    def classify(self, images: list[Image.Image]) -> list[Prediction]:
        emb = self.model.embed_images(images)
        return self.classify_embeddings(emb)

    def classify_embeddings(self, emb: np.ndarray) -> list[Prediction]:
        plain = self.folder_similarities(emb)
        sims = self.lessons.adjust(self.names, emb, plain) if self.lessons else plain
        logits = LOGIT_SCALE * sims
        logits -= logits.max(axis=1, keepdims=True)
        probs = np.exp(logits)
        probs /= probs.sum(axis=1, keepdims=True)
        preds = []
        for row, sim_row, plain_row, vec in zip(probs, sims, plain, emb):
            main_scores: dict[str, float] = {}
            for name, p in zip(self.names, row):
                main_scores[main_of(name)] = main_scores.get(main_of(name), 0.0) + float(p)
            main = max(main_scores, key=main_scores.get)
            idx = max((i for i, n in enumerate(self.names) if main_of(n) == main), key=lambda i: row[i])
            preds.append(Prediction(
                category=self.names[idx],
                confidence=main_scores[main],
                scores={n: float(p) for n, p in zip(self.names, row)},
                embedding=vec,
                best_similarity=float(max(sim_row.max(), plain_row.max())),
                main_scores=main_scores,
            ))
        return preds


# Older name, still used in a few places.
ClipClassifier = Classifier


class LazyClip:
    """The image model, loaded on first use (about 1 second); thread-safe.

    `image(img)` gives a photo fingerprint, `text([...])` text fingerprints.
    `LazyClip.create(model_dir)` returns None when the model isn't installed."""

    def __init__(self, model_dir: Path | None = None):
        import threading

        self.model_dir = model_dir
        self._model: ImageModel | None = None
        self._lock = threading.Lock()

    @classmethod
    def create(cls, model_dir: Path | None = None) -> "LazyClip | None":
        return cls(model_dir) if model_installed(model_dir) else None

    def _get(self) -> ImageModel:
        if self._model is None:
            self._model = ImageModel(self.model_dir)
        return self._model

    def image(self, img: Image.Image) -> np.ndarray:
        with self._lock:
            return self._get().embed_images([img])[0]

    def text(self, texts: list[str]) -> np.ndarray:
        with self._lock:
            return self._get().embed_text(texts)
