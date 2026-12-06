import os
from pathlib import Path

from agi.guard import stop_requested


def test_stop_file(tmp_path, monkeypatch):
    p = tmp_path / "STOP"
    monkeypatch.setenv("SASES_STOP_FILE", str(p))
    assert stop_requested() is False
    p.write_text("1", encoding="utf-8")
    assert stop_requested() is True


def test_stop_env(monkeypatch):
    monkeypatch.setenv("SASES_STOP", "1")
    assert stop_requested() is True
