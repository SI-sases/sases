"""Local NSFW moderation for avatar uploads.

Runs a quantized ViT ONNX model on CPU.  The model is provisioned with the
deployment image; runtime never downloads it.
"""
from __future__ import annotations

import io
import json
import os
from pathlib import Path

import numpy as np

_session = None
_labels = {"0": "normal", "1": "nsfw"}


def _model_path() -> Path:
    return Path(os.environ.get("SASES_NSFW_MODEL_PATH",
                              "/app/models/nsfw/model_quantized.onnx"))


def _load():
    global _session, _labels
    if _session is not None:
        return _session
    import onnxruntime as ort
    path = _model_path()
    if not path.is_file():
        raise RuntimeError(f"NSFW model missing: {path}")
    cfg = path.parent / "config.json"
    if cfg.is_file():
        try:
            _labels = json.loads(cfg.read_text(encoding="utf-8")).get("id2label", _labels)
        except Exception:
            pass
    _session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    return _session


def check(raw: bytes) -> dict:
    """Return {'ok': bool, 'score': nsfw_probability, 'label': ...}."""
    from PIL import Image

    image = Image.open(io.BytesIO(raw)).convert("RGB").resize((224, 224))
    arr = np.asarray(image, dtype=np.float32) / 255.0
    arr = (arr - 0.5) / 0.5
    arr = np.transpose(arr, (2, 0, 1))[None, ...]

    session = _load()
    logits = session.run(None, {"pixel_values": arr})[0][0]
    exp = np.exp(logits - np.max(logits))
    probs = exp / exp.sum()
    scores = {str(_labels.get(str(i), i)): float(probs[i]) for i in range(len(probs))}
    nsfw = float(scores.get("nsfw", probs[1] if len(probs) > 1 else 0.0))
    threshold = float(os.environ.get("SASES_NSFW_THRESHOLD", "0.8"))
    return {"ok": nsfw < threshold, "score": nsfw, "label": "nsfw" if nsfw >= threshold else "normal",
            "scores": scores, "threshold": threshold}
