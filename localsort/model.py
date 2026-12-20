"""On-device image classifier (CLIP ViT-B/32, ONNX, quantized).

Runs entirely on this computer's CPU with ONNX Runtime. No image, embedding or
result is ever sent anywhere.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

# Model files, where they come from, and their expected SHA-256.
# `localsort setup` downloads them once and checks the hashes; after that the
# app never needs the internet again.
MODEL_REPO = "Xenova/clip-vit-base-patch32"
MODEL_REVISION = "6b7c523703ae26e39be4b03774966f8571c7f523"  # pinned commit
MODEL_FILES = {
    "vision_model_quantized.onnx": "onnx/vision_model_quantized.onnx",
    "text_model_quantized.onnx": "onnx/text_model_quantized.onnx",
    "tokenizer.json": "tokenizer.json",
}
# Filled in from a verified download. A mismatch means the file was changed or
# corrupted, and LocalSort refuses to load it.
MODEL_SHA256: dict[str, str] = {
    "vision_model_quantized.onnx": "583fd1110a514667812fee7d684952aaf82a99b959760c8d7dca7e0ab9839299",
    "text_model_quantized.onnx": "73baab855d406190da9faa498cfedf65f15cf309f4cc7385b7b032e6d08e5c3a",
    "tokenizer.json": "f7f3b7af117d467b58374797691a6438d3e6b9e9cef800dfd5dced7f697a90cd",
}

CLIP_MEAN = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
CLIP_STD = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)
IMAGE_SIZE = 224
CONTEXT_LENGTH = 77
LOGIT_SCALE = 100.0


def default_model_dir() -> Path:
    base = os.environ.get("LOCALSORT_HOME") or Path.home() / ".localsort"
    return Path(base) / "models" / "clip-vit-b32"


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
            "Run `localsort setup` once (needs internet only for this download)."
        )
    # Hashes recorded at setup time (trust on first download), plus pinned ones.
    recorded = {}
    manifest = model_dir / "manifest.json"
    if manifest.is_file():
        recorded = json.loads(manifest.read_text()).get("sha256", {})
    for name in MODEL_FILES:
        expected = MODEL_SHA256.get(name) or recorded.get(name)
        if expected and sha256_file(model_dir / name) != expected:
            raise RuntimeError(
                f"Model file {name} does not match its expected checksum. "
                "Delete the model folder and run `localsort setup` again."
            )


def preprocess(img: Image.Image) -> np.ndarray:
    """CLIP preprocessing: resize short side to 224 (bicubic), center crop, normalize."""
    img = ImageOps.exif_transpose(img).convert("RGB")
    w, h = img.size
    scale = IMAGE_SIZE / min(w, h)
    nw, nh = max(IMAGE_SIZE, round(w * scale)), max(IMAGE_SIZE, round(h * scale))
    img = img.resize((nw, nh), Image.BICUBIC)
    left, top = (nw - IMAGE_SIZE) // 2, (nh - IMAGE_SIZE) // 2
    img = img.crop((left, top, left + IMAGE_SIZE, top + IMAGE_SIZE))
    arr = np.asarray(img, dtype=np.float32) / 255.0
    arr = (arr - CLIP_MEAN) / CLIP_STD
    return arr.transpose(2, 0, 1)  # CHW


def _normalize(x: np.ndarray) -> np.ndarray:
    return x / np.linalg.norm(x, axis=-1, keepdims=True).clip(min=1e-12)


@dataclass
class Prediction:
    category: str
    confidence: float
    scores: dict[str, float]
    embedding: np.ndarray | None = None  # image fingerprint, kept locally for learning
    learned: bool = False  # True when decided by your past corrections


class ClipClassifier:
    """Zero-shot classifier: compares each image to text descriptions of categories."""

    def __init__(self, categories: dict[str, list[str]], model_dir: Path | None = None):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.model_dir = Path(model_dir or default_model_dir())
        verify_model_dir(self.model_dir)

        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        providers = ["CPUExecutionProvider"]
        self.vision = ort.InferenceSession(
            str(self.model_dir / "vision_model_quantized.onnx"), opts, providers=providers
        )
        self.text = ort.InferenceSession(
            str(self.model_dir / "text_model_quantized.onnx"), opts, providers=providers
        )
        self.tokenizer = Tokenizer.from_file(str(self.model_dir / "tokenizer.json"))
        self.tokenizer.enable_truncation(CONTEXT_LENGTH)
        self.tokenizer.enable_padding(length=CONTEXT_LENGTH)

        self.names = list(categories)
        # One row per description; owner[i] says which category it belongs to.
        texts, owner = [], []
        for ci, name in enumerate(self.names):
            texts += categories[name]
            owner += [ci] * len(categories[name])
        self.prompt_embeds = self.embed_text(texts)
        self.owner = np.array(owner)

    # --- text side -------------------------------------------------------
    def embed_text(self, texts: list[str]) -> np.ndarray:
        enc = self.tokenizer.encode_batch(texts)
        feeds = {}
        input_names = {i.name for i in self.text.get_inputs()}
        feeds["input_ids"] = np.array([e.ids for e in enc], dtype=np.int64)
        if "attention_mask" in input_names:
            feeds["attention_mask"] = np.array([e.attention_mask for e in enc], dtype=np.int64)
        out = self.text.run(None, feeds)
        names = [o.name for o in self.text.get_outputs()]
        emb = out[names.index("text_embeds")] if "text_embeds" in names else out[0]
        return _normalize(emb.astype(np.float32))

    # --- image side ------------------------------------------------------
    def embed_images(self, images: list[Image.Image]) -> np.ndarray:
        batch = np.stack([preprocess(im) for im in images]).astype(np.float32)
        out = self.vision.run(None, {"pixel_values": batch})
        names = [o.name for o in self.vision.get_outputs()]
        emb = out[names.index("image_embeds")] if "image_embeds" in names else out[0]
        return _normalize(emb.astype(np.float32))

    def classify(self, images: list[Image.Image]) -> list[Prediction]:
        emb = self.embed_images(images)
        sims = emb @ self.prompt_embeds.T  # image x description
        # A category scores as its best-matching description, so specific
        # descriptions ("a photo of grass") are not diluted by generic ones.
        logits = np.full((len(emb), len(self.names)), -np.inf, dtype=np.float32)
        for ci in range(len(self.names)):
            logits[:, ci] = sims[:, self.owner == ci].max(axis=1)
        logits = LOGIT_SCALE * logits
        logits -= logits.max(axis=1, keepdims=True)
        probs = np.exp(logits)
        probs /= probs.sum(axis=1, keepdims=True)
        preds = []
        for row, vec in zip(probs, emb):
            i = int(row.argmax())
            preds.append(
                Prediction(
                    category=self.names[i],
                    confidence=float(row[i]),
                    scores={n: float(p) for n, p in zip(self.names, row)},
                    embedding=vec,
                )
            )
        return preds


class LazyClip:
    """The CLIP model, loaded on first use (about 1 second); thread-safe.

    `image(img)` gives an image fingerprint, `text([...])` text fingerprints.
    `LazyClip.create(model_dir)` returns None when the model isn't installed."""

    def __init__(self, model_dir: Path | None = None):
        import threading

        self.model_dir = model_dir
        self._clf: ClipClassifier | None = None
        self._lock = threading.Lock()

    @classmethod
    def create(cls, model_dir: Path | None = None) -> "LazyClip | None":
        if not (Path(model_dir or default_model_dir()) / "tokenizer.json").is_file():
            return None
        return cls(model_dir)

    def _model(self) -> ClipClassifier:
        if self._clf is None:
            self._clf = ClipClassifier({"_": ["a photo"]}, self.model_dir)
        return self._clf

    def image(self, img: Image.Image) -> np.ndarray:
        with self._lock:
            return self._model().embed_images([img])[0]

    def text(self, texts: list[str]) -> np.ndarray:
        with self._lock:
            return self._model().embed_text(texts)
