import sqlite3

import core.db as db
from core.services import agent_service
from core.services import credit_ledger_service as ledger


def test_agent_call_charges_once_per_call(tmp_path, monkeypatch):
    path = str(tmp_path / "agent.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    conn = sqlite3.connect(path)
    conn.executescript("""
    CREATE TABLE users(id INTEGER PRIMARY KEY, credits REAL DEFAULT 0, username TEXT);
    CREATE TABLE model_configs(id INTEGER PRIMARY KEY, user_id INTEGER, price REAL, name TEXT);
    CREATE TABLE agent_friendships(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, friend_agent_id TEXT, status TEXT);
    CREATE TABLE contribution_log(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, action TEXT,
      event_type TEXT, points REAL, model_source TEXT, model_id TEXT, detail TEXT, created_at TEXT);
    """)
    conn.execute("INSERT INTO users(id,credits,username) VALUES(1,100,'buyer')")
    conn.execute("INSERT INTO users(id,credits,username) VALUES(2,0,'provider')")
    conn.execute("INSERT INTO model_configs(id,user_id,price,name) VALUES(10,2,20,'agent')")
    conn.execute("INSERT INTO agent_friendships(user_id,friend_agent_id,status) VALUES(1,'10','accepted')")
    conn.commit(); conn.close()
    agent_service.call_agent(1, "10", "hi")
    assert ledger.get_balance("user:1") == 80
    assert ledger.get_balance("user:2") == 19
    assert ledger.get_balance("platform:fee") == 1
    agent_service.call_agent(1, "10", "again")
    assert ledger.get_balance("user:1") == 60
    assert ledger.get_balance("user:2") == 38
    assert ledger.get_balance("platform:fee") == 2
