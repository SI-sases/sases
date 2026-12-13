"""Enumerate WinMM MIDI devices without opening them."""
from __future__ import annotations

import ctypes
import sys


def _caps(inp: int) -> list[dict]:
    if sys.platform != "win32":
        return []
    try:
        winmm = ctypes.WinDLL("winmm")
    except Exception:
        return []
    class IN(ctypes.Structure):
        _fields_ = [("wMid", ctypes.c_uint16), ("wPid", ctypes.c_uint16),
                    ("vDriverVersion", ctypes.c_uint32), ("szPname", ctypes.c_wchar * 32),
                    ("dwSupport", ctypes.c_uint32)]
    class OUT(ctypes.Structure):
        _fields_ = [("wMid", ctypes.c_uint16), ("wPid", ctypes.c_uint16),
                    ("vDriverVersion", ctypes.c_uint32), ("szPname", ctypes.c_wchar * 32),
                    ("wTechnology", ctypes.c_uint16), ("wVoices", ctypes.c_uint16),
                    ("wNotes", ctypes.c_uint16), ("wChannelMask", ctypes.c_uint16),
                    ("dwSupport", ctypes.c_uint32)]
    out = []
    if inp:
        n = int(winmm.midiInGetNumDevs())
        for i in range(n):
            c = IN(); r = winmm.midiInGetDevCapsW(ctypes.c_void_p(i), ctypes.byref(c), ctypes.sizeof(c))
            if r == 0:
                out.append({"name": str(c.szPname), "direction": "in", "device_id": "winmm:in:" + str(i), "runtime": "unbound", "available": False})
    else:
        n = int(winmm.midiOutGetNumDevs())
        for i in range(n):
            c = OUT(); r = winmm.midiOutGetDevCapsW(ctypes.c_void_p(i), ctypes.byref(c), ctypes.sizeof(c))
            if r == 0:
                out.append({"name": str(c.szPname), "direction": "out", "device_id": "winmm:out:" + str(i), "runtime": "unbound", "available": False})
    return out


def list_devices() -> list[dict]:
    return _caps(1) + _caps(0)


def resolve(config: dict) -> dict:
    config = config or {}
    device_id = str(config.get("device_id") or "").strip()
    if not device_id:
        return {"status": "unbound", "runtime": "winmm", "error": "MIDI device not selected"}
    return {"status": "unbound", "runtime": "winmm", "device_id": device_id,
            "name": str(config.get("name") or ""),
            "error": "MIDI input/output streaming is not enabled in this build"}
