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


def _default_out(suffix: str) -> str:
    import uuid
    return str(Path("data/artifacts") / ("media_" + uuid.uuid4().hex[:16] + suffix))


def _ffmpeg(args: list, out: str) -> dict:
    p = subprocess.run([ffmpeg(), "-y"] + args, capture_output=True, text=True, timeout=240)
    if p.returncode != 0:
        raise ValueError((p.stderr or "ffmpeg failed")[-700:])
    if not os.path.isfile(out):
        raise ValueError("ffmpeg did not create output")
    return {"output": out, "bytes": os.path.getsize(out)}


def run_node(node_type: str, cfg: dict) -> dict:
    cfg = cfg or {}
    path = _resolve(str(cfg.get("path") or "").strip())
    out = _resolve(str(cfg.get("output") or "").strip())
    if not path and node_type not in ("si.media.audio.concat", "si.media.video.concat", "si.media.video.mux_audio"):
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
        out = out or _default_out("." + str(cfg.get("format") or "mp4"))
        fmt = str(cfg.get("format") or "mp4")
        info = _ffmpeg(["-i", path, "-f", fmt, out], out)
        return {"input": path, "output": out, "format": fmt, **info}
    if node_type == "si.media.video.trim":
        out = out or _default_out(".mp4")
        args = []
        if cfg.get("start"): args += ["-ss", str(cfg["start"])]
        if cfg.get("end"): args += ["-to", str(cfg["end"])]
        args += ["-i", path, "-c:v", "libx264", "-c:a", "aac", "-movflags", "+faststart", out]
        info = _ffmpeg(args, out)
        return {"input": path, "output": out, "format": "mp4", **info}
    if node_type == "si.media.video.transcode":
        out = out or _default_out(".mp4")
        vf = []
        if cfg.get("width") and cfg.get("height"):
            vf.append("scale=%d:%d" % (int(cfg["width"]), int(cfg["height"])))
        args = ["-i", path]
        if vf: args += ["-vf", ",".join(vf)]
        if cfg.get("fps"): args += ["-r", str(cfg["fps"])]
        if cfg.get("bitrate"): args += ["-b:v", str(cfg["bitrate"])]
        args += ["-c:v", "libx264", "-c:a", "aac", out]
        info = _ffmpeg(args, out)
        return {"input": path, "output": out, "format": "mp4", **info}
    if node_type == "si.media.video.thumbnail":
        out = out or _default_out(".jpg")
        args = []
        if cfg.get("time"): args += ["-ss", str(cfg["time"])]
        args += ["-i", path, "-frames:v", "1"]
        if cfg.get("width"): args += ["-vf", "scale=%d:-1" % int(cfg["width"])]
        args += [out]
        info = _ffmpeg(args, out)
        return {"input": path, "output": out, "format": "image", **info}
    if node_type == "si.media.video.concat":
        inputs = cfg.get("inputs") or []
        if not isinstance(inputs, list) or len(inputs) < 2:
            raise ValueError("video.concat requires at least two inputs")
        out = out or _default_out(".mp4")
        if cfg.get("reencode", True):
            args = []
            for p in inputs:
                args += ["-i", _resolve(str(p))]
            with_audio = bool(cfg.get("with_audio", False))
            if with_audio:
                for p in inputs:
                    try:
                        info = probe(str(p))
                    except Exception:
                        info = {}
                    if not any("Audio:" in s for s in info.get("streams") or []):
                        raise ValueError("video.concat with_audio requires audio in every input")
                filt = "".join("[%d:v][%d:a]" % (i, i) for i in range(len(inputs))) + "concat=n=%d:v=1:a=1[outv][outa]" % len(inputs)
                args += ["-filter_complex", filt, "-map", "[outv]", "-map", "[outa]", "-c:v", "libx264", "-c:a", "aac", out]
            else:
                filt = "".join("[%d:v]" % i for i in range(len(inputs))) + "concat=n=%d:v=1:a=0[outv]" % len(inputs)
                args += ["-filter_complex", filt, "-map", "[outv]", "-c:v", "libx264", out]
            info = _ffmpeg(args, out)
            return {"inputs": inputs, "output": out, "format": "mp4", "with_audio": with_audio, **info}
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
            for p in inputs:
                f.write("file '" + str(_resolve(str(p))).replace("'", "'\\''") + "'\n")
            list_path = f.name
        try:
            info = _ffmpeg(["-f", "concat", "-safe", "0", "-i", list_path, "-c", "copy", out], out)
        finally:
            try: os.unlink(list_path)
            except Exception: pass
        return {"inputs": inputs, "output": out, "format": "mp4", **info}
    if node_type == "si.media.video.extract_audio":
        out = out or _default_out(".wav")
        info = _ffmpeg(["-i", path, "-vn", "-c:a", "pcm_s16le", out], out)
        return {"input": path, "output": out, "format": "wav", **info}
    if node_type == "si.media.video.mux_audio":
        video = _resolve(str(cfg.get("video") or ""))
        audio = _resolve(str(cfg.get("audio") or ""))
        if not os.path.isfile(video) or not os.path.isfile(audio):
            raise ValueError("video.mux_audio requires video/audio files")
        out = out or _default_out(".mp4")
        args = ["-i", video, "-i", audio, "-c:v", "copy", "-c:a", "aac", "-shortest", out]
        info = _ffmpeg(args, out)
        return {"video": video, "audio": audio, "output": out, "format": "mp4", **info}
    if node_type == "si.media.audio.concat":
        inputs = cfg.get("inputs") or []
        if not isinstance(inputs, list) or len(inputs) < 2:
            raise ValueError("audio.concat requires at least two inputs")
        out = out or _default_out(".wav")
        args = []
        for p in inputs:
            args += ["-i", _resolve(str(p))]
        filt = "".join("[%d:a]" % i for i in range(len(inputs))) + "concat=n=%d:v=0:a=1[outa]" % len(inputs)
        args += ["-filter_complex", filt, "-map", "[outa]", out]
        info = _ffmpeg(args, out)
        return {"inputs": inputs, "output": out, "format": "wav", **info}
    raise ValueError("unsupported media node")
