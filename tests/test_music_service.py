import math
import tempfile
import wave
from pathlib import Path

from core.services import music_service


def _score(pitch=69, duration=1):
    return {"version": 1, "tempo": 120, "tuning": 440, "tracks": [{"id": "m", "instrument": "sine", "notes": [{"pitch": pitch, "start": 0, "duration": duration, "velocity": 0.8}]}]}


def test_a4_is_440():
    assert abs(music_service.note_freq(69) - 440.0) < 1e-6


def test_c4_equal_temperament():
    assert abs(music_service.note_freq(60) - 261.6255653) < 1e-4


def test_beat_seconds():
    assert abs(music_service.beat_seconds(120) - 0.5) < 1e-9


def test_validate_rejects_bad_pitch():
    s = _score(pitch=200)
    try:
        music_service.validate_score(s)
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_render_frames():
    pcm = music_service.synth_score(_score(), 44100)
    assert len(pcm) == 22050 * 2
    with tempfile.TemporaryDirectory() as d:
        info = music_service.write_wav(pcm, str(Path(d) / "a.wav"))
        assert info["frames"] == 22050
        with wave.open(str(Path(d) / "a.wav"), "rb") as w:
            assert w.getframerate() == 44100
            assert w.getnchannels() == 1


def test_project_conversion_mute_solo():
    project = {"tempo": 100, "tracks": [
        {"id": "a", "name": "A", "notes": [{"pitch": 60, "start": 0, "duration": 1, "velocity": .5}]},
        {"id": "b", "name": "B", "solo": True, "notes": [{"pitch": 62, "start": 0, "duration": 1, "velocity": .7}]},
    ]}
    score = music_service.project_to_score(project)
    assert score["tempo"] == 100
    assert len(score["tracks"]) == 1
    assert score["tracks"][0]["id"] == "b"


def test_project_velocity_kept():
    project = {"tempo": 120, "tracks": [{"notes": [{"pitch": 60, "start": 0, "duration": 1, "velocity": .33}]}]}
    score = music_service.project_to_score(project)
    assert abs(score["tracks"][0]["notes"][0]["velocity"] - .33) < 1e-9
