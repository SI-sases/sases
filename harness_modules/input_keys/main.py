import ctypes
import time

user32 = ctypes.windll.user32
VK_SHIFT = 0x10
VK_RETURN = 0x0D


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


def _tap(vk, shift=False):
    scan = user32.MapVirtualKeyW(vk, 0)
    if shift:
        shift_scan = user32.MapVirtualKeyW(VK_SHIFT, 0)
        user32.keybd_event(VK_SHIFT, shift_scan, 0, 0)
    user32.keybd_event(vk, scan, 0, 0)
    user32.keybd_event(vk, scan, 0x0002, 0)
    if shift:
        user32.keybd_event(VK_SHIFT, shift_scan, 0x0002, 0)


def _type(text):
    count = 0
    for ch in str(text):
        code = user32.VkKeyScanW(ord(ch))
        if code == -1 or code == 0xFFFF:
            continue
        vk = code & 0xFF
        shift = bool((code >> 8) & 1)
        _tap(vk, shift)
        count += 1
        time.sleep(0.01)
    return count


def run(params):
    text = str(params.get("text") or "")
    if not params.get("confirm"):
        return {"ok": True, "dry_run": True, "length": len(text)}
    focused = _focus(params.get("window_title"))
    time.sleep(0.2)
    typed = _type(text)
    time.sleep(0.2)
    if params.get("submit"):
        _tap(VK_RETURN)
    return {"ok": True, "focused": focused, "typed": typed,
            "submitted": bool(params.get("submit"))}
