"""Enumerate Windows audio devices without opening or loading drivers."""
from __future__ import annotations

import json
import subprocess
import sys


def _ps_json(cmd: str):
    if sys.platform != "win32":
        return []
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                           capture_output=True, timeout=20)
        raw = p.stdout or b""
        text = ""
        for enc in ("utf-8-sig", "gbk"):
            try:
                text = raw.decode(enc).strip()
                break
            except Exception:
                continue
        if not text:
            return []
        data = json.loads(text)
        return data if isinstance(data, list) else [data]
    except Exception:
        return []


def list_devices() -> list[dict]:
    rows = _ps_json("Get-CimInstance Win32_SoundDevice | Select-Object Name,Manufacturer,Status,DeviceID | ConvertTo-Json -Compress")
    out = []
    for r in rows:
        out.append({"name": str(r.get("Name") or ""),
                    "manufacturer": str(r.get("Manufacturer") or ""),
                    "status": str(r.get("Status") or ""),
                    "device_id": str(r.get("DeviceID") or ""),
                    "driver": "wasapi",
                    "runtime": "unbound",
                    "available": False})
    return out


def resolve(config: dict) -> dict:
    config = config or {}
    device_id = str(config.get("device_id") or "").strip()
    if not device_id:
        return {"status": "unbound", "runtime": "wasapi", "error": "audio device not selected"}
    return {"status": "unbound", "runtime": "wasapi", "device_id": device_id,
            "name": str(config.get("name") or ""),
            "sample_rate": int(config.get("sample_rate") or 44100),
            "buffer_size": int(config.get("buffer_size") or 480),
            "error": "WASAPI/ASIO streaming is not enabled in this build"}
