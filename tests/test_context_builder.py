import sqlite3

import core.db as db
from core.services import context_builder


def _setup(path):
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE agent_summary(conversation_id INTEGER PRIMARY KEY, summary TEXT,
      covered_until_id INTEGER, summary_message_id INTEGER);
    CREATE TABLE agent_messages(id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id INTEGER,
      run_id INTEGER, seq INTEGER, role TEXT, content TEXT, tool_calls TEXT,
      tool_call_id TEXT, created_at TEXT, compacted INTEGER DEFAULT 0);
    """)
    return c


def test_context_builder_trims_old(tmp_path, monkeypatch):
    path = str(tmp_path / "c.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    c = _setup(path)
    for i in range(40):
        c.execute("INSERT INTO agent_messages(conversation_id,seq,role,content) VALUES(1,?,?,?)",
                  (i + 1, "user", "x" * 2000))
    c.execute("INSERT INTO agent_messages(conversation_id,seq,role,content) VALUES(1,41,'user','NEWEST')")
    c.commit(); c.close()
    monkeypatch.setenv("SASES_CTX_WINDOW", "6000")
    out = context_builder.build(1, system_prompt="s")
    assert out["trimmed"] > 0
    assert out["messages"][-1]["content"] == "NEWEST"


def test_context_builder_keeps_tool_pair_start(tmp_path, monkeypatch):
    path = str(tmp_path / "t.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    c = _setup(path)
    c.execute("INSERT INTO agent_messages(conversation_id,seq,role,content) VALUES(1,1,'user','old')")
    c.execute("INSERT INTO agent_messages(conversation_id,seq,role,content,tool_calls) VALUES(1,2,'assistant','',?)",
              ('[{"id":"1","function":{"name":"fs.read","arguments":"{}"}}]',))
    c.execute("INSERT INTO agent_messages(conversation_id,seq,role,content,tool_call_id) VALUES(1,3,'tool','result','1')")
    c.execute("INSERT INTO agent_messages(conversation_id,seq,role,content) VALUES(1,4,'assistant','done')")
    c.commit(); c.close()
    monkeypatch.setenv("SASES_CTX_WINDOW", "131072")
    out = context_builder.build(1)
    assert out["messages"][0]["role"] != "tool"
