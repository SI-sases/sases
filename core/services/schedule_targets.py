"""Execution targets for scheduled tasks.

The default target is the SASES conversation.  A desktop target is allowed only
when the schedule explicitly carries window/coordinates, so a task never gains
arbitrary GUI control by accident.
"""
from __future__ import annotations

import json
import time
from pathlib import Path


def _artifact_root() -> Path:
    # Prefer a non-system drive for task artifacts; fall back to local data.
    for base in (Path("D:/SASES-Tasks"), Path.home() / "SASES-Tasks"):
        if base.parent.exists():
            return base / "schedule_runs"
    return Path("data") / "schedule_runs"


def _save_result(task_id: str, payload: dict, before=None, after=None) -> dict:
    root = _artifact_root()
    root.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    path = root / f"{task_id}-{stamp}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    saved = {"result_path": str(path)}
    try:
        if before is not None:
            bp = root / f"{task_id}-{stamp}-before.png"
            before.save(bp)
            saved["before"] = str(bp)
        if after is not None:
            ap = root / f"{task_id}-{stamp}-after.png"
            after.save(ap)
            saved["after"] = str(ap)
    except Exception:
        pass
    return saved


def _input_desktop_locked() -> bool:
    try:
        import ctypes
        user32 = ctypes.windll.user32
        h = user32.OpenInputDesktop(0, False, 0x0001)
        if not h:
            return True
        user32.CloseDesktop(h)
        return False
    except Exception:
        return False


def run_desktop_window(task: dict, text: str) -> dict:
    """Focus a named window, click the configured input, paste, send, verify."""
    if _input_desktop_locked():
        return {"ok": False, "target": "desktop_window", "error": "desktop_locked"}
    from agi.remote_gui import focus, type_text
    from harness_modules.screen_click.main import run as click
    from PIL import ImageGrab, ImageChops

    cfg = task.get("target_config") or {}
    if isinstance(cfg, str):
        try:
            cfg = json.loads(cfg)
        except Exception:
            cfg = {}
    window = str(cfg.get("window") or "").strip()
    if not window:
        return {"ok": False, "error": "target window is required"}
    x, y = int(cfg.get("x") or 0), int(cfg.get("y") or 0)
    region = cfg.get("region")
    before = after = None
    try:
        if region and len(region) == 4:
            before = ImageGrab.grab(bbox=tuple(int(v) for v in region))
        focus(window)
        click({"x": x, "y": y, "confirm": True, "window_title": window})
        time.sleep(0.3)
        type_text(text)
        type_text("\n")
        time.sleep(1.0)
        if region and len(region) == 4:
            after = ImageGrab.grab(bbox=tuple(int(v) for v in region))
        changed = 0.0
        if before is not None and after is not None and before.size == after.size:
            diff = ImageChops.difference(before.convert("RGB"), after.convert("RGB"))
            changed = sum(1 for px in diff.getdata() if px != (0, 0, 0)) / max(1, before.width * before.height)
        result = {"ok": True, "target": "desktop_window", "window": window,
                  "x": x, "y": y, "changed_ratio": round(changed, 4)}
        result.update(_save_result(str(task.get("id") or "task"), result, before, after))
        return result
    except Exception as exc:
        result = {"ok": False, "target": "desktop_window", "window": window, "error": str(exc)}
        result.update(_save_result(str(task.get("id") or "task"), result, before, after))
        return result
