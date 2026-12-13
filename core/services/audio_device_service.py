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
    out = []
    try:
        import sounddevice as sd
        for idx, d in enumerate(sd.query_devices()):
            try:
                host = sd.query_hostapis(d["hostapi"])["name"]
            except Exception:
                host = ""
            out.append({"name": str(d.get("name") or ""),
                        "device_id": "portaudio:" + str(idx),
                        "portaudio_index": int(idx),
                        "hostapi": host,
                        "max_input_channels": int(d.get("max_input_channels") or 0),
                        "max_output_channels": int(d.get("max_output_channels") or 0),
                        "default_samplerate": float(d.get("default_samplerate") or 44100),
                        "driver": "wasapi" if "WASAPI" in str(host) else str(host).lower(),
                        "runtime": "portaudio",
                        "available": True})
        if out:
            return out
    except Exception:
        pass
    rows = _ps_json("Get-CimInstance Win32_SoundDevice | Select-Object Name,Manufacturer,Status,DeviceID | ConvertTo-Json -Compress")
    for r in rows:
        out.append({"name": str(r.get("Name") or ""), "manufacturer": str(r.get("Manufacturer") or ""),
                    "status": str(r.get("Status") or ""), "device_id": str(r.get("DeviceID") or ""),
                    "driver": "wasapi", "runtime": "unbound", "available": False})
    return out


def _find_portaudio(config: dict):
    try:
        import sounddevice as sd
    except Exception:
        return None
    idx = config.get("portaudio_index")
    if idx is not None:
        try:
            d = sd.query_devices(int(idx))
            return int(idx), d
        except Exception:
            pass
    name = str(config.get("name") or "").strip().lower()
    if not name:
        return None
    for i, d in enumerate(sd.query_devices()):
        if name in str(d.get("name") or "").lower():
            return i, d
    return None


def record(config: dict, out: str, duration: float = 2.0) -> dict:
    import numpy as np
    import sounddevice as sd
    found = _find_portaudio(config)
    if not found:
        raise ValueError("audio input device not available")
    idx, dev = found
    sr = int(config.get("sample_rate") or dev.get("default_samplerate") or 44100)
    ch = max(1, min(2, int(dev.get("max_input_channels") or 1)))
    data = sd.rec(int(max(0.1, float(duration)) * sr), samplerate=sr, channels=ch, device=idx, dtype="float32")
    sd.wait()
    pcm = (np.clip(data, -1, 1) * 32767).astype("<i2")
    import wave
    from pathlib import Path as _P
    _P(out).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(ch); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm.tobytes())
    return {"output": str(out), "format": "wav", "sample_rate": sr, "channels": ch, "frames": int(len(data))}


def play(config: dict) -> dict:
    import sounddevice as sd
    import wave
    from pathlib import Path as _P
    from core.services.media_service import _resolve
    found = _find_portaudio(config)
    if not found:
        raise ValueError("audio output device not available")
    idx, dev = found
    path = str(config.get("path") or "").strip()
    if not path:
        raise ValueError("audio output requires config.path")
    path = _resolve(path)
    with wave.open(path, "rb") as w:
        sr = w.getframerate(); ch = w.getnchannels(); pcm = w.readframes(w.getnframes())
    import numpy as np
    data = np.frombuffer(pcm, dtype="<i2").astype("float32") / 32768.0
    if ch > 1: data = data.reshape(-1, ch)
    sd.play(data, sr, device=idx); sd.wait()
    return {"output": path, "format": "wav", "sample_rate": sr, "channels": ch, "played": True}

def resolve(config: dict) -> dict:
    config = config or {}
    found = _find_portaudio(config)
    if found:
        idx, dev = found
        return {"status": "ready", "runtime": "portaudio", "portaudio_index": int(idx),
                "name": str(dev.get("name") or config.get("name") or ""),
                "device_id": "portaudio:" + str(idx),
                "sample_rate": int(config.get("sample_rate") or dev.get("default_samplerate") or 44100),
                "buffer_size": int(config.get("buffer_size") or 480),
                "available": True}
    device_id = str(config.get("device_id") or "").strip()
    if not device_id:
        return {"status": "unbound", "runtime": "portaudio", "error": "audio device not selected"}
    return {"status": "unbound", "runtime": "portaudio", "device_id": device_id,
            "name": str(config.get("name") or ""),
            "error": "audio device not available; install/start the device"}
