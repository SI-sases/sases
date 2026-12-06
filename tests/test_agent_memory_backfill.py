import sqlite3

import core.db as db
from core.services import agent_memory


def test_backfill_incremental(tmp_path, monkeypatch):
    path = str(tmp_path / "m.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE messages(id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id INTEGER,
      sender TEXT, content TEXT);
    CREATE TABLE agent_summary(conversation_id INTEGER PRIMARY KEY, summary TEXT, covered_message_id INTEGER);
    CREATE TABLE agent_messages(id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id INTEGER,
      run_id INTEGER, seq INTEGER, role TEXT, content TEXT, tool_calls TEXT, tool_call_id TEXT,
      created_at TEXT, compacted INTEGER DEFAULT 0, UNIQUE(conversation_id, seq));
    """)
    c.execute("INSERT INTO messages(conversation_id,sender,content) VALUES(1,'user','old goal at ZH')")
    c.execute("INSERT INTO messages(conversation_id,sender,content) VALUES(1,'assistant','need filename')")
    c.execute("INSERT INTO messages(conversation_id,sender,content) VALUES(1,'user','filename 123')")
    c.execute("INSERT INTO agent_messages(conversation_id,seq,role,content) VALUES(1,1,'user','filename 123')")
    c.commit(); c.close()
    assert agent_memory.backfill(1) == 2
    roles = [m["content"] for m in agent_memory.history(1)]
    assert "old goal at ZH" in roles
    assert "need filename" in roles
