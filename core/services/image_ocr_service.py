"""Local image OCR for node-editor chat attachments."""
from __future__ import annotations

import os
from pathlib import Path

_engine = None


def _get_engine():
    global _engine
    if _engine is None:
        from rapidocr_onnxruntime import RapidOCR
        _engine = RapidOCR()
    return _engine


def ocr_image(path: str) -> str:
    try:
        engine = _get_engine()
        result, _ = engine(path)
        lines = []
        for item in result or []:
            if len(item) >= 3 and float(item[2]) >= 0.35:
                lines.append(str(item[1]))
        return "\n".join(lines)[:4000]
    except Exception as exc:
        return f"[OCR unavailable: {exc}]"


def describe_attachment(user_id: int, attachment: dict) -> dict:
    from core.services import upload_service
    item = upload_service.get_attachment(str(attachment.get("file_id") or ""))
    if not item or int(item.get("user_id") or 0) != int(user_id):
        return {"name": attachment.get("name", ""), "text": "", "width": 0, "height": 0, "error": "not found"}
    path = os.path.join(upload_service.UPLOAD_DIR, str(item.get("stored_path") or ""))
    width = height = 0
    try:
        from PIL import Image
        with Image.open(path) as im:
            width, height = im.size
    except Exception:
        pass
    return {"name": item.get("original_name") or attachment.get("name", ""), "text": ocr_image(path), "width": width, "height": height, "error": ""}
