"""OCR text boxes for pixel-only windows; no app-specific assumptions."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image

_ENGINE = None


@dataclass
class TextBox:
    text: str
    bbox: tuple[int, int, int, int]
    score: float

    @property
    def center(self) -> tuple[int, int]:
        x, y, w, h = self.bbox
        return x + w // 2, y + h // 2


def engine():
    global _ENGINE
    if _ENGINE is None:
        from rapidocr_onnxruntime import RapidOCR
        _ENGINE = RapidOCR()
    return _ENGINE


def read(image: Image.Image | str) -> list[TextBox]:
    if isinstance(image, str):
        image = Image.open(image)
    array = np.array(image.convert("RGB"))
    result, _ = engine()(array)
    boxes: list[TextBox] = []
    for item in result or []:
        points, text, score = item
        xs = [float(p[0]) for p in points]
        ys = [float(p[1]) for p in points]
        x, y = int(min(xs)), int(min(ys))
        w, h = int(max(xs) - x), int(max(ys) - y)
        if w > 0 and h > 0 and text:
            boxes.append(TextBox(str(text), (x, y, w, h), float(score)))
    return boxes
