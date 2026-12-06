"""Closed-loop desktop input with screenshot verification.

This is deliberately conservative: it clicks a known target, types, captures the
same region again, and marks input_blocked if the pixels did not change.
"""
from __future__ import annotations

import argparse
import json
import ctypes
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageGrab

from harness_modules.screen_click.main import run as click
from .remote_gui import focus, type_text


def _foreground_title() -> str:
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def _grab(region: tuple[int, int, int, int]) -> Image.Image:
    return ImageGrab.grab(bbox=region)


def _diff_ratio(a: Image.Image, b: Image.Image) -> float:
    if a.size != b.size:
        return 1.0
    diff = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
    box = diff.getbbox()
    if not box:
        return 0.0
    changed = 0
    total = a.width * a.height
    for pixel in diff.getdata():
        if pixel != (0, 0, 0):
            changed += 1
    return changed / max(1, total)


def attempt(window: str, x: int, y: int, text: str,
            region: tuple[int, int, int, int]) -> dict:
    focus(window)
    before = _grab(region)
    click({"x": x, "y": y, "confirm": True, "window_title": window})
    time.sleep(0.5)
    foreground = _foreground_title()
    if window.lower() not in foreground.lower():
        result = {"window": window, "foreground": foreground, "x": x, "y": y,
                  "text": text, "input_received": False,
                  "status": "remote_not_capturing"}
        Path("data").mkdir(exist_ok=True)
        Path("data/desktop_agent.last.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return result
    type_text(text)
    time.sleep(0.8)
    after = _grab(region)
    ratio = _diff_ratio(before, after)
    result = {
        "window": window,
        "x": x,
        "y": y,
        "text": text,
        "changed_ratio": round(ratio, 5),
        "input_received": ratio > 0.01,
        "status": "input_received" if ratio > 0.01 else "input_blocked",
    }
    Path("data").mkdir(exist_ok=True)
    Path("data/desktop_agent.last.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--window", default="LAPTOP-DMER3NT0")
    parser.add_argument("--x", type=int, required=True)
    parser.add_argument("--y", type=int, required=True)
    parser.add_argument("--text", required=True)
    parser.add_argument("--region", default="430,675,700,715")
    args = parser.parse_args()
    region = tuple(int(v) for v in args.region.split(","))
    result = attempt(args.window, args.x, args.y, args.text, region)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["input_received"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
