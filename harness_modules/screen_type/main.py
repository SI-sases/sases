"""Generic keyboard/clipboard input tool."""
from __future__ import annotations

import time


def run(params):
    from agi.remote_gui import focus, set_clipboard, _combo, VK_CONTROL, VK_V, VK_RETURN
    window = str(params.get("window") or "").strip()
    hotkey = str(params.get("hotkey") or "").strip().lower()
    if hotkey:
        if window:
            focus(window)
        key_map = {"win": 0x5B, "ctrl": 0x11, "alt": 0x12, "shift": 0x10,
                   "r": 0x52, "e": 0x45, "f4": 0x73, "escape": 0x1B, "enter": 0x0D,
                   "tab": 0x09, "space": 0x20}
        vks = [key_map.get(part) for part in hotkey.replace(" ", "").split("+") if part]
        if not vks or any(v is None for v in vks):
            raise ValueError("unsupported hotkey")
        _combo(*vks)
        return {"ok": True, "window": window, "hotkey": hotkey}
    text = str(params.get("text") or "")
    if window:
        focus(window)
    x, y = params.get("x"), params.get("y")
    if x is not None and y is not None and params.get("confirm"):
        from harness_modules.screen_click.main import run as click
        click({"x": int(x), "y": int(y), "confirm": True, "window_title": window})
        time.sleep(0.2)
    set_clipboard(text)
    _combo(VK_CONTROL, VK_V)
    time.sleep(0.2)
    if params.get("send"):
        _combo(VK_RETURN)
    return {"ok": True, "window": window, "text_length": len(text),
            "send": bool(params.get("send"))}
