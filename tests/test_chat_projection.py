from core.services.chat_projection import project


def test_user_projection():
    out = project({"id": 1, "role": "user", "content": "hi"}, turn_id=9)
    assert out == [("user", {"turn_id": 9, "agent_message_id": 1, "content": "hi"})]


def test_tool_pair_projection():
    row = {"id": 2, "role": "assistant", "content": "",
           "tool_calls": '[{"id":"c1","function":{"name":"fs.read","arguments":"{}"}}]'}
    assert project(row, 9)[0][0] == "tool_call"
    assert project({"id": 3, "role": "tool", "content": "r",
                    "tool_call_id": "c1"}, 9)[0][0] == "tool_result"


def test_final_projection():
    out = project({"id": 4, "role": "assistant", "content": "done"}, 9)
    assert out[0][0] == "assistant_final"
    assert out[0][1]["content"] == "done"


def test_projection_into_chat_events_idempotent(tmp_path, monkeypatch):
    import sqlite3
    import core.db as db
    from core.services import chat_event_service
    path = str(tmp_path / "e.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE chat_events(id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id INTEGER,
      turn_id INTEGER, seq INTEGER, type TEXT, payload_json TEXT, source_key TEXT,
      created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE UNIQUE INDEX idx_seq ON chat_events(conversation_id, seq);
    CREATE UNIQUE INDEX idx_src ON chat_events(conversation_id, source_key);
    """)
    c.commit(); c.close()
    row = {"id": 5, "role": "user", "content": "hi"}
    assert len(chat_event_service.project_agent_message(1, row, turn_id=9)) == 1
    assert len(chat_event_service.project_agent_message(1, row, turn_id=9)) == 0
