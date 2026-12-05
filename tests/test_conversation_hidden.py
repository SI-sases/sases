import sqlite3

import core.db as db
from core.services.message import conversations


def test_hidden_subagent_conversation_is_not_listed(tmp_path, monkeypatch):
    path = str(tmp_path / "conv.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    conn = sqlite3.connect(path)
    conn.executescript("""
    CREATE TABLE conversations(id INTEGER PRIMARY KEY, user_id INTEGER, agent_id TEXT, title TEXT,
      unread_count INTEGER DEFAULT 0, is_pinned INTEGER DEFAULT 0, updated_at TEXT, target_user_id INTEGER,
      is_friend_chat INTEGER DEFAULT 0, friend_mode TEXT, skill_ids TEXT, hidden INTEGER DEFAULT 0,
      is_subagent INTEGER DEFAULT 0);
    CREATE TABLE messages(id INTEGER PRIMARY KEY, conversation_id INTEGER, content TEXT, sender TEXT,
      sender_agent_id TEXT);
    CREATE TABLE model_configs(id TEXT PRIMARY KEY, name TEXT, provider TEXT, model_name TEXT);
    INSERT INTO conversations(id,user_id,title,updated_at,hidden,is_subagent) VALUES(1,1,'main','2026-01-01',0,0);
    INSERT INTO conversations(id,user_id,title,updated_at,hidden,is_subagent) VALUES(2,1,'child','2026-01-02',1,1);
    INSERT INTO messages(conversation_id,content,sender) VALUES(1,'hello','user');
    INSERT INTO messages(conversation_id,content,sender) VALUES(2,'child','assistant');
    """)
    conn.commit(); conn.close()
    items = conversations.list_conversations(1)
    assert [x["id"] for x in items] == [1]
