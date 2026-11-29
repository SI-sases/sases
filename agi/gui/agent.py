"""Generic observe -> ground -> act -> verify loop."""
from __future__ import annotations

import ctypes
import time

from . import actor, ground, scene, verify


def _foreground() -> str:
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def type_into(window: str, text: str, hint: str = "", check: bool = True,
              visual_fallback: bool = True) -> dict:
    actor.activate(window)
    current = scene.observe(window)
    target = ground.find_editable(current, hint)
    if target is None:
        if visual_fallback and hint:
            from .visual import type_into_visual
            return type_into_visual(window, text, hint)
        return {"ok": False, "status": "no_editable_element", "window": window}
    if _foreground().lower() != current.window.lower():
        return {"ok": False, "status": "window_not_active",
                "foreground": _foreground(), "window": current.window}
    actor.type_into_element(current.window, target, text)
    time.sleep(0.5)
    if not check:
        return {"ok": True, "status": "typed_unverified", "target": target.name}
    after_scene = scene.observe(window)
    result = verify.verify_text(after_scene, target, text)
    result.update({"window": current.window, "target": target.name, "role": target.role})
    if not result["ok"]:
        foreground = _foreground()
        if foreground.lower() != current.window.lower():
            result["status"] = "wrong_target"
            result["foreground"] = foreground
    return result


def type_into_resilient(window: str, text: str, hint: str = "",
                        max_attempts: int = 3) -> dict:
    """UIA/OCR first, then vision grounding; bounded attempts and abort."""
    attempts = []
    result = type_into(window, text, hint, visual_fallback=True)
    attempts.append({"strategy": "uia_ocr", "result": result})
    if result.get("ok"):
        return {"ok": True, "strategy": "uia_ocr", "attempts": attempts}
    if not hint:
        return {"ok": False, "status": result.get("status"), "attempts": attempts}
    from . import vision
    from .visual import capture_window, read_window, find_text
    from harness_modules.screen_click.main import run as click
    from ..remote_gui import type_text
    import time as _time
    for index in range(max(0, max_attempts - 1)):
        bbox, image = capture_window(window)
        grounded = vision.ground(image, hint)
        attempts.append({"strategy": "vision", "result": grounded})
        if not grounded.get("ok"):
            break
        px, py = grounded["point"]
        click({"x": bbox[0] + px, "y": bbox[1] + py, "confirm": True, "window_title": window})
        type_text(text)
        _time.sleep(0.6)
        _, boxes = read_window(window)
        if find_text(boxes, text):
            return {"ok": True, "strategy": "vision", "attempts": attempts}
    return {"ok": False, "status": "all_strategies_failed", "attempts": attempts}
