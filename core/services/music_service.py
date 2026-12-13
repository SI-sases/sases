"""Deterministic 12-TET score rendering. No black-box audio generation."""
from __future__ import annotations

import json
import math
import wave
from pathlib import Path


def note_freq(pitch: int, tuning: float = 440.0) -> float:
    return float(tuning) * (2.0 ** ((int(pitch) - 69) / 12.0))


def beat_seconds(tempo: float) -> float:
    return 60.0 / float(tempo)


def validate_score(score: dict) -> dict:
    if not isinstance(score, dict):
        raise ValueError("score must be an object")
    tempo = float(score.get("tempo", 120))
    if tempo < 20 or tempo > 300:
        raise ValueError("tempo must be 20..300")
    tuning = float(score.get("tuning", 440))
    if tuning < 400 or tuning > 480:
        raise ValueError("tuning must be 400..480")
    tracks = score.get("tracks")
    if not isinstance(tracks, list) or not tracks:
        raise ValueError("score.tracks required")
    for track in tracks:
        if not isinstance(track, dict):
            raise ValueError("track must be an object")
        notes = track.get("notes")
        if not isinstance(notes, list):
            raise ValueError("track.notes required")
        for n in notes:
            pitch = int(n.get("pitch", -1))
            start = float(n.get("start", 0))
            duration = float(n.get("duration", 0))
            velocity = float(n.get("velocity", 1))
            if pitch < 0 or pitch > 127:
                raise ValueError("pitch must be 0..127")
            if start < 0 or duration <= 0:
                raise ValueError("note start/duration invalid")
            if velocity < 0 or velocity > 1:
                raise ValueError("velocity must be 0..1")
    return score


def _osc(kind: str, phase):
    import numpy as np
    if kind == "square":
        return np.sign(np.sin(phase))
    if kind == "saw":
        return 2.0 * ((phase / (2 * np.pi)) % 1.0) - 1.0
    if kind == "triangle":
        return 2.0 * np.abs(2.0 * ((phase / (2 * np.pi)) % 1.0) - 1.0) - 1.0
    return np.sin(phase)


def _env(n: int, sr: int, attack=0.01, decay=0.08, sustain=0.75, release=0.12):
    import numpy as np
    t = np.arange(n, dtype=np.float32) / float(sr)
    dur = n / float(sr)
    a = max(0.001, min(attack, dur * 0.4))
    d = max(0.001, min(decay, dur * 0.4))
    r = max(0.001, min(release, dur * 0.5))
    e = np.ones(n, dtype=np.float32) * float(sustain)
    e = np.where(t < a, t / a, e)
    e = np.where((t >= a) & (t < a + d), 1.0 - (1.0 - sustain) * ((t - a) / d), e)
    e = np.where(t > dur - r, sustain * (dur - t) / r, e)
    return np.clip(e, 0.0, 1.0)


def synth_score(score: dict, sample_rate: int = 44100) -> bytes:
    import numpy as np
    validate_score(score)
    tempo = float(score.get("tempo", 120)); tuning = float(score.get("tuning", 440))
    spb = beat_seconds(tempo)
    total_beats = 1.0
    for track in score["tracks"]:
        for n in track["notes"]:
            total_beats = max(total_beats, float(n["start"]) + float(n["duration"]))
    total_samples = max(1, int(math.ceil(total_beats * spb * sample_rate)))
    mix = np.zeros(total_samples, dtype=np.float32)
    for track in score["tracks"]:
        kind = str(track.get("instrument") or "sine").lower()
        for n in track["notes"]:
            start = int(float(n["start"]) * spb * sample_rate)
            dur = max(1, int(float(n["duration"]) * spb * sample_rate))
            end = min(total_samples, start + dur)
            if end <= start:
                continue
            t = np.arange(start, end, dtype=np.float32) / float(sample_rate)
            phase = 2 * np.pi * note_freq(n["pitch"], tuning) * t
            wave_data = _osc(kind, phase).astype(np.float32)
            wave_data *= _env(end - start, sample_rate) * float(n.get("velocity", 0.8))
            mix[start:end] += wave_data
    peak = float(np.max(np.abs(mix))) if len(mix) else 0.0
    if peak > 0.98:
        mix = mix * (0.98 / peak)
    pcm = (np.clip(mix, -1.0, 1.0) * 32767).astype("<i2").tobytes()
    return pcm


def write_wav(pcm: bytes, out: str, sample_rate: int = 44100) -> dict:
    path = Path(out); path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(int(sample_rate))
        w.writeframes(pcm)
    return {"path": str(path), "bytes": path.stat().st_size, "sample_rate": int(sample_rate), "frames": len(pcm) // 2}


def run_node(node_type: str, cfg: dict, upstream=None) -> dict:
    cfg = cfg or {}
    score = cfg.get("score")
    if isinstance(score, str):
        score = json.loads(score)
    if node_type == "si.music.score":
        if not score:
            raise ValueError("si.music.score requires config.score")
        validate_score(score)
        return {"score": score, "format": "score"}
    if node_type in ("si.music.synth", "si.music.render"):
        if not score:
            for item in upstream or []:
                res = item.get("result") if isinstance(item, dict) else None
                if isinstance(res, dict) and res.get("score"):
                    score = res["score"]; break
        if not score:
            raise ValueError("music render requires score input")
        render = cfg.get("output")
        if not render:
            import uuid
            render = str(Path("data/artifacts") / ("music_" + uuid.uuid4().hex[:16] + ".wav"))
        sr = int(cfg.get("sample_rate") or 44100)
        pcm = synth_score(score, sr)
        info = write_wav(pcm, render, sr)
        return {"output": info["path"], "url": "/artifacts/" + Path(info["path"]).name, "format": "wav", **info, "score": score}
    raise ValueError("unsupported music node")
