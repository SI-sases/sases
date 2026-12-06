"""Generic, reusable verification checks for engineering runs."""
from __future__ import annotations
import ctypes, hashlib, json, os, subprocess, urllib.request
from pathlib import Path

def _sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def _http(url: str) -> tuple[bool, str]:
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url, timeout=10) as resp:
            body = resp.read().decode("utf-8", "replace")
            data = json.loads(body) if body.strip().startswith("{") else {}
        return (bool(data.get("ok")) if data else resp.status < 400), body[:1000]
    except Exception as exc:
        return False, str(exc)

def _window(title: str) -> tuple[bool, str]:
    if os.name != "nt":
        return False, "not windows"
    import time
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    CB = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    found = []
    def cb(hwnd, _):
        n = user32.GetWindowTextLengthW(hwnd)
        if n:
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if title.lower() in buf.value.lower() and user32.IsWindowVisible(hwnd):
                found.append(buf.value)
        return True
    user32.EnumWindows(CB(cb), 0)
    return bool(found), json.dumps(found, ensure_ascii=False)

def _command(cmd: str) -> tuple[bool, str]:
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=120)
    return p.returncode == 0, (p.stdout + p.stderr)[-1000:]

def run(spec: str) -> dict:
    kind, _, arg = str(spec).partition(":")
    kind = kind.strip().lower()
    if kind == "file":
        ok = Path(arg).is_file()
        return {"ok": ok, "kind": kind, "target": arg, "detail": "exists" if ok else "missing"}
    if kind == "sha256":
        path, _, expected = arg.rpartition(":")
        actual = _sha(path) if Path(path).is_file() else ""
        return {"ok": bool(actual and actual == expected), "kind": kind, "target": path,
                "detail": actual, "expected": expected}
    if kind == "http":
        ok, detail = _http(arg)
        return {"ok": ok, "kind": kind, "target": arg, "detail": detail}
    if kind == "window":
        ok, detail = _window(arg)
        return {"ok": ok, "kind": kind, "target": arg, "detail": detail}
    if kind == "command":
        ok, detail = _command(arg)
        return {"ok": ok, "kind": kind, "target": arg, "detail": detail}
    return {"ok": False, "kind": kind, "target": arg, "detail": "unknown check"}
