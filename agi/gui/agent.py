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
