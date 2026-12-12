import ctypes
import ctypes.wintypes as wt

user32 = ctypes.windll.user32
SW_RESTORE = 9
SW_SHOW = 5


def _title(hwnd):
    n = user32.GetWindowTextLengthW(hwnd)
    if n <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def _windows():
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            title = _title(hwnd)
            if title:
                found.append({
                    "hwnd": int(hwnd),
                    "title": title,
                    "minimized": bool(user32.IsIconic(hwnd)),
                })
        return True

    user32.EnumWindows(cb, 0)
    return found


def run(params):
    title = str(params.get("title") or "").strip()
    windows = _windows()
    if params.get("list_only") or not title:
        return {"ok": True, "windows": windows[:50], "count": len(windows)}
    match = next((w for w in windows if title.lower() in w["title"].lower()), None)
    if not match:
        return {"ok": False, "error": "window_not_found", "title": title, "windows": windows[:20]}
    if not params.get("confirm"):
        return {"ok": True, "dry_run": True, "window": match}
    hwnd = match["hwnd"]
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    else:
        user32.ShowWindow(hwnd, SW_SHOW)
    # Foreground activation is restricted unless the calling thread is
    # attached to the current foreground thread.
    fg = int(user32.GetForegroundWindow())
    fg_thread = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    target_thread = user32.GetWindowThreadProcessId(hwnd, None)
    attached = False
    if fg_thread and target_thread and fg_thread != target_thread:
        attached = bool(user32.AttachThreadInput(fg_thread, target_thread, True))
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040)
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(fg_thread, target_thread, False)
    ok = int(user32.GetForegroundWindow()) == hwnd
    if not ok:
        try:
            user32.SwitchToThisWindow(hwnd, True)
            ok = int(user32.GetForegroundWindow()) == hwnd
        except Exception:
            pass
    if not ok:
        try:
            user32.keybd_event(0x12, 0, 0, 0)
            user32.keybd_event(0x12, 0, 2, 0)
            user32.SetForegroundWindow(hwnd)
            ok = int(user32.GetForegroundWindow()) == hwnd
        except Exception:
            pass
    restored = bool(user32.IsWindowVisible(hwnd)) and not bool(user32.IsIconic(hwnd))
    return {"ok": restored, "window": match, "restored": restored, "foreground": ok}
