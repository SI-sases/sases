import sqlite3
from core.services import voice


def test_voice_disabled_by_default(monkeypatch):
    monkeypatch.delenv("SASES_VOICE_ENABLED", raising=False)
    assert voice.enabled() is False
    assert voice.status()["enabled"] is False


def test_voice_schema(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "users.db"))
    voice.ensure_schema(conn)
    assert conn.execute("SELECT name FROM sqlite_master WHERE name='voice_sessions'").fetchone()
    conn.close()
