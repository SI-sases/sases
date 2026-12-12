import ctypes
import time
import importlib.util
import os

user32 = ctypes.windll.user32


def _load_clipboard():
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "clipboard_write", "main.py")
    spec = importlib.util.spec_from_file_location("clipboard_write", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _focus(title):
    if not title:
        return False
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(hwnd, _):
        n = user32.GetWindowTextLengthW(hwnd)
        if n:
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if str(title).lower() in buf.value.lower():
                found.append(int(hwnd))
        return True

    user32.EnumWindows(cb, 0)
    if not found:
        return False
    hwnd = found[0]
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    user32.SetForegroundWindow(hwnd)
    return int(user32.GetForegroundWindow()) == hwnd


def _key(vk, up=False):
    user32.keybd_event(vk, 0, 0x0002 if up else 0, 0)


def _combo(ctrl=False, shift=False, vk=0x56):
    if ctrl:
        _key(0x11)
    if shift:
        _key(0x10)
    _key(vk)
    _key(vk, True)
    if shift:
        _key(0x10, True)
    if ctrl:
        _key(0x11, True)


def run(params):
    text = str(params.get("text") or "")
    if not params.get("confirm"):
        return {"ok": True, "dry_run": True, "length": len(text)}
    clipboard = _load_clipboard()
    clipboard.run({"text": text, "confirm": True})
    # RDP clipboard synchronisation is asynchronous; wait before Ctrl+V.
    time.sleep(max(0.0, min(float(params.get("clipboard_delay") or 2.0), 5.0)))
    focused = _focus(params.get("window_title"))
    time.sleep(0.2)
    _combo(ctrl=True, vk=0x56)
    time.sleep(0.2)
    if params.get("submit"):
        _key(0x0D)
        _key(0x0D, True)
    return {"ok": True, "length": len(text), "focused": focused,
            "pasted": True, "submitted": bool(params.get("submit"))}
