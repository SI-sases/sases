import sqlite3

import core.db as db
from core.services import chat_event_service as svc


def _setup(path):
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE chat_turns(id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id INTEGER, user_id INTEGER,
      status TEXT, request_id TEXT, created_at TEXT, started_at TEXT, finished_at TEXT);
    CREATE TABLE chat_events(id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id INTEGER, turn_id INTEGER,
      seq INTEGER, type TEXT, payload_json TEXT, created_at TEXT);
    CREATE UNIQUE INDEX idx_chat_events_seq ON chat_events(conversation_id, seq);
    """)
    c.commit(); c.close()


def test_turn_and_events(tmp_path, monkeypatch):
    path = str(tmp_path / "c.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    _setup(path)
    tid = svc.create_turn(1, 7)
    a = svc.append_event(1, tid, "user", {"text": "hi"})
    b = svc.append_event(1, tid, "assistant_delta", {"text": "ok"})
    assert a["seq"] == 1 and b["seq"] == 2
    events = svc.list_events(1, after_seq=1)
    assert len(events) == 1 and events[0]["type"] == "assistant_delta"
    assert svc.finish_turn(tid, "completed")
