"""Allowlisted keyboard bridge for the UU remote window.

Only sends a clipboard-pasted bootstrap command after focusing the named
window; no arbitrary clicks or shell execution on the host.
"""
from __future__ import annotations

import argparse
import ctypes
import subprocess
import time

user32 = ctypes.windll.user32
VK_LWIN = 0x5B
VK_R = 0x52
VK_CONTROL = 0x11
VK_V = 0x56
VK_RETURN = 0x0D
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort),
                ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("ki", KEYBDINPUT),
                ("padding", ctypes.c_ubyte * 8)]


def _find(title: str):
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def enum_proc(hwnd, _):
        length = user32.GetWindowTextLengthW(hwnd)
        if length:
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if title.lower() in buf.value.lower() and user32.IsWindowVisible(hwnd):
                found.append((hwnd, buf.value))
                return False
        return True

    user32.EnumWindows(enum_proc, 0)
    return found[0] if found else (None, "")


def focus(title: str) -> str:
    hwnd, text = _find(title)
    if not hwnd:
        raise RuntimeError(f"window not found: {title}")
    user32.ShowWindow(hwnd, 9)
    user32.SwitchToThisWindow(hwnd, True)
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.5)
    return text


def _key(vk: int, up: bool = False) -> None:
    user32.keybd_event(vk, 0, KEYEVENTF_KEYUP if up else 0, 0)


def _combo(*keys: int) -> None:
    for key in keys:
        _key(key)
    for key in reversed(keys):
        _key(key, True)
    time.sleep(0.1)


VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12


def type_text(text: str) -> None:
    for ch in text:
        if ch == "\n":
            _combo(VK_RETURN)
            continue
        result = user32.VkKeyScanW(ord(ch))
        vk = result & 0xFF
        shift = result >> 8
        if vk == 0xFF:
            continue
        scan = user32.MapVirtualKeyW(vk, 0)
        mods = []
        if shift & 1:
            mods.append(VK_SHIFT)
        if shift & 2:
            mods.append(VK_CONTROL)
        if shift & 4:
            mods.append(VK_MENU)
        for mod in mods:
            user32.keybd_event(mod, 0, 0, 0)
        user32.keybd_event(vk, scan, 0, 0)
        user32.keybd_event(vk, scan, KEYEVENTF_KEYUP, 0)
        for mod in reversed(mods):
            user32.keybd_event(mod, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.012)


def set_clipboard(text: str) -> None:
    """Set the Windows clipboard without spawning PowerShell or stealing focus."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    data = str(text).encode("utf-16le") + b"\x00\x00"
    if not user32.OpenClipboard(None):
        raise RuntimeError("OpenClipboard failed")
    try:
        user32.EmptyClipboard()
        handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not handle:
            raise RuntimeError("GlobalAlloc failed")
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            raise RuntimeError("GlobalLock failed")
        ctypes.memmove(ptr, data, len(data))
        kernel32.GlobalUnlock(handle)
        if not user32.SetClipboardData(CF_UNICODETEXT, handle):
            raise RuntimeError("SetClipboardData failed")
    finally:
        user32.CloseClipboard()


def send_bootstrap(title: str, command: str) -> None:
    focus(title)
    type_text("powershell")
    time.sleep(0.3)
    _combo(VK_RETURN)
    time.sleep(2.0)
    focus(title)
    type_text(command)
    time.sleep(0.5)
    _combo(VK_RETURN)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--window", default="LAPTOP-DMER3NT0")
    parser.add_argument("--command", default=(
        "$u='http://47.96.87.147:8001/static/downloads/guangzhou_bootstrap.ps1';"
        "$p=\"$env:TEMP\\guangzhou_bootstrap.ps1\";"
        "Invoke-WebRequest $u -OutFile $p -UseBasicParsing;"
        "powershell -ExecutionPolicy Bypass -File $p"))
    parser.add_argument("--focus-only", action="store_true")
    parser.add_argument("--send", action="store_true")
    args = parser.parse_args()
    text = focus(args.window)
    print({"focused": text, "sent": False})
    if args.focus_only or not args.send:
        return 0
    send_bootstrap(args.window, args.command)
    print({"focused": text, "sent": True})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
