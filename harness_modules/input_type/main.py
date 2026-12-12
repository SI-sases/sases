import ctypes
import ctypes.wintypes as wt
import time

user32 = ctypes.windll.user32
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
VK_RETURN = 0x0D


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.POINTER(wt.ULONG))]


class _INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _U)]


def _focus(title):
    if not title:
        return False
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(hwnd, _):
        n = user32.GetWindowTextLengthW(hwnd)
        if n:
            b = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, b, n + 1)
            if str(title).lower() in b.value.lower():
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


def _send_unicode(text):
    events = []
    for ch in str(text):
        code = ord(ch)
        for flags in (KEYEVENTF_UNICODE, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP):
            events.append(_INPUT(type=INPUT_KEYBOARD,
                                 ki=KEYBDINPUT(0, code, flags, 0, None)))
    if not events:
        return 0
    arr = (_INPUT * len(events))(*events)
    user32.SendInput(len(events), arr, ctypes.sizeof(_INPUT))
    return len(text)


def run(params):
    text = str(params.get("text") or "")
    if not params.get("confirm"):
        return {"ok": True, "dry_run": True, "length": len(text)}
    focused = _focus(params.get("window_title"))
    time.sleep(0.2)
    n = _send_unicode(text)
    time.sleep(0.2)
    if params.get("submit"):
        for flags in (0, KEYEVENTF_KEYUP):
            ev = _INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(VK_RETURN, 0, flags, 0, None))
            user32.SendInput(1, ctypes.byref(ev), ctypes.sizeof(_INPUT))
    return {"ok": True, "focused": focused, "typed": n,
            "submitted": bool(params.get("submit"))}
