"""Generic keyboard/clipboard input tool."""
from __future__ import annotations

import time


def run(params):
    from agi.remote_gui import focus, set_clipboard, _combo, VK_CONTROL, VK_V, VK_RETURN
    window = str(params.get("window") or "").strip()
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
