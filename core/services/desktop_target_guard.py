"""Identify a remote/local desktop window and verify its visible target marker."""
from __future__ import annotations

import base64
import ctypes
import hashlib
import hmac
import json
import os
import secrets
import time
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from PIL import ImageGrab

u32 = ctypes.windll.user32
EnumWindows = u32.EnumWindows
WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)


@dataclass
class WindowInfo:
    hwnd: int
    pid: int
    title: str
    klass: str
    visible: bool
    iconic: bool
    rect: tuple[int, int, int, int]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _pid_of(hwnd: int) -> int:
    pid = ctypes.c_ulong()
    u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def _title_of(hwnd: int) -> str:
    n = u32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    u32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def _class_of(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    u32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _rect_of(hwnd: int) -> tuple[int, int, int, int]:
    class RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                    ("right", ctypes.c_long), ("bottom", ctypes.c_long)]
    r = RECT()
    u32.GetWindowRect(hwnd, ctypes.byref(r))
    return (int(r.left), int(r.top), int(r.right), int(r.bottom))


def list_windows(title_contains: str = "") -> list[WindowInfo]:
    out: list[WindowInfo] = []
    needle = str(title_contains or "").lower()

    def cb(hwnd, _):
        title = _title_of(hwnd)
        if needle and needle not in title.lower():
            return True
        out.append(WindowInfo(
            hwnd=int(hwnd), pid=_pid_of(hwnd), title=title, klass=_class_of(hwnd),
            visible=bool(u32.IsWindowVisible(hwnd)), iconic=bool(u32.IsIconic(hwnd)),
            rect=_rect_of(hwnd)))
        return True

    EnumWindows(WNDENUMPROC(cb), 0)
    return out


def capture_window(hwnd: int, path: str) -> str:
    info = next((w for w in list_windows() if w.hwnd == int(hwnd)), None)
    if not info:
        raise ValueError("window not found")
    if info.iconic or not info.visible:
        raise ValueError("window is minimized or hidden")
    left, top, right, bottom = info.rect
    if right <= left or bottom <= top:
        raise ValueError("window has no visible rectangle")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    ImageGrab.grab(bbox=(left, top, right, bottom)).save(out)
    return str(out)


def verify_visible_marker(image_path: str, expected_node_id: str,
                          nonce: str = "", expected_role: str = "remote",
                          user_id: int | None = None) -> dict:
    """Read a large SASES TARGET marker from a screenshot with the vision model."""
    from harness_modules.screen_vision.main import run as vision_run
    prompt = (
        "Read the large target marker in this screenshot. Return JSON only, no markdown: "
        '{"marker_visible": true, "role": "remote", "node_id": "...", "nonce": "...", "host": "..."}. '
        "If the screenshot does not contain a large SASES TARGET marker, return marker_visible false. "
        "Do not infer from the window title."
    )
    result = vision_run({"image_path": image_path, "prompt": prompt, "user_id": user_id})
    answer = str(result.get("answer") or "")
    m = re.search(r"\{.*\}", answer, re.S)
    parsed: dict[str, Any] = {}
    if m:
        try:
            parsed = json.loads(m.group(0))
        except Exception:
            parsed = {}
    ok = bool(parsed.get("marker_visible"))
    if str(parsed.get("node_id") or "") != str(expected_node_id):
        ok = False
    if nonce and str(parsed.get("nonce") or "") != str(nonce):
        ok = False
    if expected_role and str(parsed.get("role") or "") != str(expected_role):
        ok = False
    return {"ok": ok, "marker": parsed, "raw": answer[:1000], "image_path": image_path}


def assert_target(hwnd: int, expected_node_id: str, nonce: str,
                  screenshot_path: str, expected_role: str = "remote",
                  user_id: int | None = None) -> dict:
    """Metadata is not enough; a visible marker must be verified before acting."""
    info = next((w for w in list_windows() if w.hwnd == int(hwnd)), None)
    if not info:
        return {"ok": False, "error": "window_not_found", "expected_node_id": expected_node_id}
    if info.iconic or not info.visible:
        return {"ok": False, "error": "window_minimized_or_hidden", "window": info.as_dict()}
    try:
        image = capture_window(hwnd, screenshot_path)
        marker = verify_visible_marker(image, expected_node_id, nonce, expected_role, user_id)
    except Exception as exc:
        return {"ok": False, "error": "marker_verification_failed: " + str(exc),
                "window": info.as_dict()}
    result = {"ok": bool(marker.get("ok")), "window": info.as_dict(),
              "window_fingerprint": {"hwnd": info.hwnd, "pid": info.pid,
                                     "rect": list(info.rect), "title": info.title},
              "marker": marker, "expected_node_id": expected_node_id,
              "expected_role": expected_role}
    if result["ok"]:
        result.update(issue_lease(result["window_fingerprint"], 10))
    return result


_LEASE_ROOT = Path(__file__).resolve().parents[2]
_LEASE_KEY = _LEASE_ROOT / "data" / "target_lease.key"
_LEASE_USED = _LEASE_ROOT / "data" / "target_lease_used.json"


def _lease_secret() -> bytes:
    env = os.environ.get("SASES_TARGET_LEASE_KEY", "").strip()
    if env:
        return env.encode("utf-8")
    _LEASE_KEY.parent.mkdir(parents=True, exist_ok=True)
    if _LEASE_KEY.is_file():
        return base64.b64decode(_LEASE_KEY.read_text(encoding="ascii").strip())
    raw = secrets.token_bytes(32)
    _LEASE_KEY.write_text(base64.b64encode(raw).decode("ascii"), encoding="ascii")
    try:
        os.chmod(_LEASE_KEY, 0o600)
    except OSError:
        pass
    return raw


def _lease_sign(body: str) -> str:
    return hmac.new(_lease_secret(), body.encode("ascii"), hashlib.sha256).hexdigest()


def _lease_used() -> set[str]:
    try:
        return set(json.loads(_LEASE_USED.read_text(encoding="utf-8")))
    except Exception:
        return set()


def _mark_used(token: str) -> None:
    used = _lease_used()
    used.add(token)
    _LEASE_USED.parent.mkdir(parents=True, exist_ok=True)
    _LEASE_USED.write_text(json.dumps(sorted(used)[-200:]), encoding="utf-8")


def issue_lease(fingerprint: dict[str, Any], ttl_seconds: int = 10) -> dict[str, Any]:
    """Issue a self-contained one-shot lease (cross-process, HMAC protected)."""
    ttl = max(1, int(ttl_seconds))
    payload = {"fingerprint": dict(fingerprint), "exp": int(time.time()) + ttl,
               "nonce": secrets.token_urlsafe(12)}
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")
    token = body + "." + _lease_sign(body)
    return {"lease_id": token, "expires_in": ttl, "window_fingerprint": dict(fingerprint)}


def consume_lease(lease_id: str, hwnd: int) -> dict[str, Any]:
    """Consume a lease once; reject expiry, replay or a changed window."""
    token = str(lease_id or "")
    if token in _lease_used():
        return {"ok": False, "error": "lease_already_used"}
    try:
        body, sig = token.rsplit(".", 1)
        if not hmac.compare_digest(sig, _lease_sign(body)):
            return {"ok": False, "error": "lease_signature_invalid"}
        payload = json.loads(base64.urlsafe_b64decode(body.encode("ascii")))
    except Exception:
        return {"ok": False, "error": "lease_invalid"}
    if int(payload.get("exp") or 0) < int(time.time()):
        return {"ok": False, "error": "lease_expired"}
    fingerprint = payload.get("fingerprint") or {}
    if int(fingerprint.get("hwnd") or 0) != int(hwnd):
        return {"ok": False, "error": "window_changed"}
    info = next((w for w in list_windows() if w.hwnd == int(hwnd)), None)
    if not info or info.iconic or not info.visible:
        return {"ok": False, "error": "window_unavailable"}
    if list(info.rect) != list(fingerprint.get("rect") or []):
        return {"ok": False, "error": "window_geometry_changed"}
    _mark_used(token)
    return {"ok": True, "window_fingerprint": info.as_dict()}
