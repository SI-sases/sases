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



def _vlq(n: int) -> bytes:
    n = max(0, int(n))
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


def score_to_midi(score: dict, ticks_per_beat: int = 480) -> bytes:
    validate_score(score)
    tempo = float(score.get("tempo", 120))
    events = []
    us_per_beat = int(60000000 / tempo)
    events.append((0, 0, b"\xff\x51\x03" + us_per_beat.to_bytes(3, "big")))
    for track in score["tracks"]:
        for n in track["notes"]:
            start = int(round(float(n["start"]) * ticks_per_beat))
            end = int(round((float(n["start"]) + float(n["duration"])) * ticks_per_beat))
            pitch = int(n["pitch"])
            vel = max(1, min(127, int(round(float(n.get("velocity", 0.8)) * 127))))
            events.append((start, 1, bytes([0x90, pitch, vel])))
            events.append((end, 0, bytes([0x80, pitch, 0])))
    events.sort(key=lambda x: (x[0], x[1]))
    track = bytearray()
    last = 0
    for tick, _order, data in events:
        track += _vlq(tick - last); track += data; last = tick
    track += _vlq(0) + b"\xff\x2f\x00"
    header = b"MThd" + (6).to_bytes(4, "big") + (0).to_bytes(2, "big") + (1).to_bytes(2, "big") + int(ticks_per_beat).to_bytes(2, "big")
    return header + b"MTrk" + len(track).to_bytes(4, "big") + bytes(track)


def normalize_project(project: dict) -> dict:
    if not isinstance(project, dict):
        raise ValueError("project must be an object")
    tempo = float(project.get("tempo", 120))
    if tempo < 20 or tempo > 300:
        raise ValueError("tempo must be 20..300")
    tracks = project.get("tracks")
    if not isinstance(tracks, list) or not tracks:
        raise ValueError("project.tracks required")
    out = {"version": int(project.get("version", 1)), "tempo": tempo,
           "time_signature": project.get("time_signature") or [4, 4],
           "tracks": [], "instrument_slots": project.get("instrument_slots") or []}
    for i, tr in enumerate(tracks):
        if not isinstance(tr, dict):
            raise ValueError("track must be an object")
        notes = tr.get("notes") or []
        if not isinstance(notes, list):
            raise ValueError("track.notes must be a list")
        clean = []
        for n in notes:
            pitch = int(n.get("pitch", -1)); start = float(n.get("start", 0))
            duration = float(n.get("duration", 0)); velocity = float(n.get("velocity", .8))
            if pitch < 0 or pitch > 127 or start < 0 or duration <= 0 or velocity < 0 or velocity > 1:
                raise ValueError("invalid note")
            clean.append({"pitch": pitch, "start": start, "duration": duration,
                          "velocity": velocity, "channel": int(n.get("channel", 1))})
        out["tracks"].append({"id": str(tr.get("id") or ("track_" + str(i + 1))),
                              "name": str(tr.get("name") or ("Track " + str(i + 1))),
                              "instrument_slot": str(tr.get("instrument_slot") or ""),
                              "mute": bool(tr.get("mute", False)),
                              "solo": bool(tr.get("solo", False)),
                              "volume": float(tr.get("volume", .8)),
                              "pan": float(tr.get("pan", 0)),
                              "notes": clean})
    return out


def project_to_score(project: dict) -> dict:
    p = normalize_project(project)
    tracks = []
    solo = any(t.get("solo") for t in p["tracks"])
    for tr in p["tracks"]:
        if tr.get("mute") or (solo and not tr.get("solo")):
            continue
        tracks.append({"id": tr["id"], "instrument": "sine", "notes": tr["notes"]})
    return {"version": 1, "tempo": p["tempo"], "tuning": 440,
            "time_signature": p["time_signature"], "tracks": tracks}


def _read_vlq(data: bytes, i: int):
    value = 0
    while True:
        b = data[i]; i += 1
        value = (value << 7) | (b & 0x7F)
        if not (b & 0x80):
            return value, i


def midi_to_project(data: bytes) -> dict:
    if data[:4] != b"MThd":
        raise ValueError("not a MIDI file")
    hlen = int.from_bytes(data[4:8], "big")
    fmt = int.from_bytes(data[8:10], "big")
    ntrks = int.from_bytes(data[10:12], "big")
    div = int.from_bytes(data[12:14], "big") or 480
    pos = 8 + hlen
    tempo = 120.0
    tracks = []
    slots = []
    for ti in range(ntrks):
        if data[pos:pos + 4] != b"MTrk":
            break
        length = int.from_bytes(data[pos + 4:pos + 8], "big")
        body = data[pos + 8:pos + 8 + length]
        pos += 8 + length
        i = 0; tick = 0; status = 0; name = "Track " + str(ti + 1)
        notes = []; open_notes = {}
        while i < len(body):
            delta, i = _read_vlq(body, i); tick += delta
            if i >= len(body): break
            b = body[i]
            if b < 0x80:
                if not status: raise ValueError("MIDI running status missing")
                status = status
            else:
                status = b; i += 1
            typ = status & 0xF0
            if status == 0xFF:
                meta = body[i]; i += 1
                ln, i = _read_vlq(body, i); payload = body[i:i + ln]; i += ln
                if meta == 0x51 and ln == 3:
                    us = int.from_bytes(payload, "big"); tempo = 60000000.0 / max(1, us)
                elif meta in (0x03, 0x04):
                    try: name = payload.decode("utf-8", "ignore") or name
                    except Exception: pass
                elif meta == 0x2F:
                    break
                continue
            if typ in (0x80, 0x90):
                pitch = body[i]; vel = body[i + 1]; i += 2
                if typ == 0x90 and vel > 0:
                    open_notes[pitch] = (tick, vel)
                elif pitch in open_notes:
                    start, v = open_notes.pop(pitch)
                    notes.append({"pitch": int(pitch), "start": start / float(div),
                                  "duration": max(1, tick - start) / float(div),
                                  "velocity": max(.01, min(1.0, v / 127.0)), "channel": (status & 0x0F) + 1})
                continue
            if typ in (0xC0, 0xD0):
                i += 1; continue
            if typ in (0xA0, 0xB0, 0xE0):
                i += 2; continue
        for pitch, (start, v) in open_notes.items():
            notes.append({"pitch": int(pitch), "start": start / float(div), "duration": 1.0,
                          "velocity": max(.01, min(1.0, v / 127.0)), "channel": 1})
        if notes:
            tracks.append({"id": "track_" + str(len(tracks) + 1), "name": name,
                           "instrument_slot": "", "mute": False, "solo": False,
                           "volume": .8, "pan": 0, "notes": sorted(notes, key=lambda n: n["start"])})
            slots.append({"id": "slot_" + str(len(slots) + 1), "name": "", "kind": "external", "runtime": "external"})
    if not tracks:
        tracks = [{"id": "track_1", "name": "Track 1", "instrument_slot": "", "mute": False, "solo": False, "volume": .8, "pan": 0, "notes": []}]
    return {"version": 1, "tempo": round(tempo, 3), "time_signature": [4, 4], "tracks": tracks, "instrument_slots": slots}

def run_node(node_type: str, cfg: dict, upstream=None) -> dict:
    cfg = cfg or {}
    score = cfg.get("score")
    if isinstance(score, str):
        score = json.loads(score)
    if node_type == "si.music.midi.import":
        path = str(cfg.get("path") or "").strip()
        if not path:
            raise ValueError("midi import requires config.path")
        from core.services.media_service import _resolve as _resolve_media
        data = Path(_resolve_media(path)).read_bytes()
        project = midi_to_project(data)
        return {"project": project, "score": project_to_score(project), "format": "project", "bytes": len(data)}
    if node_type == "si.music.project":
        project = cfg.get("project")
        if isinstance(project, str):
            project = json.loads(project)
        if not project:
            raise ValueError("si.music.project requires config.project")
        p = normalize_project(project)
        return {"project": p, "score": project_to_score(p), "format": "project"}
    if node_type == "si.music.score":
        if not score:
            raise ValueError("si.music.score requires config.score")
        validate_score(score)
        return {"score": score, "format": "score"}
    if node_type == "si.music.midi.export":
        if not score:
            for item in upstream or []:
                res = item.get("result") if isinstance(item, dict) else None
                if isinstance(res, dict) and res.get("project"):
                    score = project_to_score(res["project"]); break
                if isinstance(res, dict) and res.get("score"):
                    score = res["score"]; break
        if not score:
            raise ValueError("midi export requires score input")
        import uuid
        data = score_to_midi(score)
        out = str(Path("data/artifacts") / ("music_" + uuid.uuid4().hex[:16] + ".mid"))
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_bytes(data)
        return {"output": out, "url": "/artifacts/" + Path(out).name, "format": "midi", "bytes": len(data), "score": score}
    if node_type in ("si.music.synth", "si.music.render"):
        if not score:
            for item in upstream or []:
                res = item.get("result") if isinstance(item, dict) else None
                if isinstance(res, dict) and res.get("project"):
                    score = project_to_score(res["project"]); break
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
