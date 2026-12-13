"""Basic media node execution via imageio-ffmpeg."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path


def _resolve(path: str) -> str:
    path = str(path or "")
    if path.startswith("/uploads/"):
        from core.services import upload_service
        return os.path.join(upload_service.UPLOAD_DIR, os.path.basename(path))
    return path


def ffmpeg() -> str:
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def probe(path: str) -> dict:
    path = _resolve(path)
    exe = ffmpeg()
    p = subprocess.run([exe, "-hide_banner", "-i", path], capture_output=True, text=True, timeout=30)
    text = (p.stderr or "") + "\n" + (p.stdout or "")
    duration = 0.0
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    if m:
        duration = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    streams = []
    for line in text.splitlines():
        if "Stream #" in line:
            streams.append(line.strip()[:300])
    if not os.path.isfile(path):
        raise ValueError("media file not found")
    return {"path": path, "duration": duration, "streams": streams, "size": os.path.getsize(path)}


def run_node(node_type: str, cfg: dict) -> dict:
    cfg = cfg or {}
    path = _resolve(str(cfg.get("path") or "").strip())
    out = _resolve(str(cfg.get("output") or "").strip())
    if not path:
        raise ValueError("media node requires config.path")
    if node_type in ("si.media.audio.load", "si.media.video.load"):
        return probe(path)
    if node_type == "si.media.audio.trim":
        if not out:
            raise ValueError("audio.trim requires config.output")
        start = str(cfg.get("start") or "0")
        end = str(cfg.get("end") or "")
        args = [ffmpeg(), "-y", "-ss", start]
        if end:
            args += ["-to", end]
        args += ["-i", path, "-c", "copy", out]
        p = subprocess.run(args, capture_output=True, text=True, timeout=120)
        if p.returncode != 0:
            raise ValueError((p.stderr or "ffmpeg failed")[-500:])
        return {"input": path, "output": out, "start": start, "end": end}
    if node_type == "si.media.video.export":
        if not out:
            raise ValueError("video.export requires config.output")
        fmt = str(cfg.get("format") or "mp4")
        p = subprocess.run([ffmpeg(), "-y", "-i", path, "-f", fmt, out], capture_output=True, text=True, timeout=180)
        if p.returncode != 0:
            raise ValueError((p.stderr or "ffmpeg failed")[-500:])
        return {"input": path, "output": out, "format": fmt}
    raise ValueError("unsupported media node")
