"""Pixel-only window perception: screenshot, OCR, click, verify."""
from __future__ import annotations

import ctypes
import time

from PIL import ImageGrab

from harness_modules.screen_click.main import run as click
from ..remote_gui import focus, type_text
from . import ocr
from .ocr import TextBox

user32 = ctypes.windll.user32


def _find_window(title: str):
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def enum_proc(hwnd, _):
        length = user32.GetWindowTextLengthW(hwnd)
        if length:
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if title.lower() in buf.value.lower() and user32.IsWindowVisible(hwnd):
                found.append((hwnd, buf.value))
                return False
        return True

    user32.EnumWindows(enum_proc, 0)
    return found[0] if found else (None, "")


def _rect(hwnd) -> tuple[int, int, int, int]:
    class RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                    ("right", ctypes.c_long), ("bottom", ctypes.c_long)]
    rect = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top


def read_window(title: str) -> tuple[tuple[int, int, int, int], list[TextBox]]:
    hwnd, _ = _find_window(title)
    if not hwnd:
        raise RuntimeError("window_not_found")
    x, y, w, h = _rect(hwnd)
    image = ImageGrab.grab(bbox=(x, y, x + w, y + h))
    boxes = ocr.read(image)
    absolute = [TextBox(b.text, (b.bbox[0] + x, b.bbox[1] + y, b.bbox[2], b.bbox[3]), b.score)
                for b in boxes]
    return (x, y, w, h), absolute


def find_text(boxes: list[TextBox], hint: str) -> TextBox | None:
    needle = hint.lower()
    for box in boxes:
        if needle in box.text.lower():
            return box
    return None


def type_into_visual(window: str, text: str, hint: str) -> dict:
    focus(window)
    _, before = read_window(window)
    target = find_text(before, hint)
    if target is None:
        return {"ok": False, "status": "ocr_target_not_found", "window": window}
    x, y, w, h = target.bbox
    point = (min(x + w + 60, x + w + 200), y + h // 2)
    click({"x": point[0], "y": point[1], "confirm": True, "window_title": window})
    time.sleep(0.3)
    type_text(text)
    time.sleep(0.6)
    _, after = read_window(window)
    joined = " ".join(box.text for box in after)
    ok = text in joined
    return {
        "ok": ok,
        "status": "input_received" if ok else "ocr_input_not_received",
        "window": window,
        "hint": hint,
        "click": point,
        "text": joined[:200],
    }
