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
_hash_ok = None


def _model_path() -> Path:
    return Path(os.environ.get("SASES_NSFW_MODEL_PATH",
                              "/app/models/nsfw/model_quantized.onnx"))


def _verify_hash(path: Path) -> bool:
    global _hash_ok
    if _hash_ok is not None:
        return _hash_ok
    digest_file = path.parent / "model.sha256"
    if not digest_file.is_file():
        _hash_ok = True
        return True
    import hashlib
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    _hash_ok = h.hexdigest().strip().lower() == digest_file.read_text(encoding="utf-8").strip().lower()
    return _hash_ok


def status() -> dict:
    path = _model_path()
    try:
        ok = path.is_file() and _verify_hash(path)
    except Exception:
        ok = False
    version = ""
    meta = path.parent / "MODEL.json"
    if meta.is_file():
        try:
            version = str(json.loads(meta.read_text(encoding="utf-8")).get("version") or "")
        except Exception:
            pass
    return {"ready": bool(ok), "path": str(path), "hash_ok": bool(_hash_ok),
            "version": version}


def _load():
    global _session, _labels
    if _session is not None:
        return _session
    import onnxruntime as ort
    path = _model_path()
    if not path.is_file():
        raise RuntimeError(f"NSFW model missing: {path}")
    if not _verify_hash(path):
        raise RuntimeError(f"NSFW model hash mismatch: {path}")
    cfg = path.parent / "config.json"
    if cfg.is_file():
        try:
            _labels = json.loads(cfg.read_text(encoding="utf-8")).get("id2label", _labels)
        except Exception:
            pass
    _session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    return _session


def check(raw: bytes, threshold: float | None = None) -> dict:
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
    threshold = float(threshold if threshold is not None
                      else os.environ.get("SASES_NSFW_THRESHOLD", "0.8"))
    return {"ok": nsfw < threshold, "score": nsfw, "label": "nsfw" if nsfw >= threshold else "normal",
            "scores": scores, "threshold": threshold}


def user_threshold(conn, user_id: int) -> float:
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS avatar_moderation_settings (user_id INTEGER PRIMARY KEY, threshold REAL, updated_at TEXT)")
        row = conn.execute("SELECT threshold FROM avatar_moderation_settings WHERE user_id=?", (user_id,)).fetchone()
        if row and row[0] is not None:
            return float(row[0])
    except Exception:
        pass
    return float(os.environ.get("SASES_NSFW_THRESHOLD", "0.8"))


def set_user_threshold(conn, user_id: int, threshold: float) -> float:
    threshold = max(0.1, min(0.99, float(threshold)))
    conn.execute("CREATE TABLE IF NOT EXISTS avatar_moderation_settings (user_id INTEGER PRIMARY KEY, threshold REAL, updated_at TEXT)")
    conn.execute("INSERT INTO avatar_moderation_settings(user_id,threshold,updated_at) VALUES(?,?,datetime('now')) "
                 "ON CONFLICT(user_id) DO UPDATE SET threshold=excluded.threshold,updated_at=excluded.updated_at",
                 (user_id, threshold))
    conn.commit()
    return threshold
