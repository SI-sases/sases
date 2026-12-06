import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient
from jose import jwt

import core.db as db
from core.auth_service import SECRET_KEY
from core.api_routes import message_routes


def _setup(path):
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE conversations(id INTEGER PRIMARY KEY, user_id INTEGER, agent_id TEXT);
    INSERT INTO conversations(id,user_id,agent_id) VALUES(1,7,'coder');
    CREATE TABLE chat_turns(id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id INTEGER, user_id INTEGER,
      status TEXT, request_id TEXT, created_at TEXT, started_at TEXT, finished_at TEXT);
    CREATE TABLE chat_events(id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id INTEGER, turn_id INTEGER,
      seq INTEGER, type TEXT, payload_json TEXT, created_at TEXT);
    CREATE TABLE supervisor_runs(id INTEGER PRIMARY KEY, conversation_id INTEGER, status TEXT, finished_at TEXT);
    INSERT INTO chat_turns(id,conversation_id,user_id,status) VALUES(5,1,7,'running');
    """)
    c.commit(); c.close()


def test_cancel_appends_turn_end(tmp_path, monkeypatch):
    path = str(tmp_path / "c.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    _setup(path)
    app = FastAPI(); app.include_router(message_routes.router)
    client = TestClient(app)
    token = jwt.encode({"sub": "7"}, SECRET_KEY, algorithm="HS256")
    r = client.post("/messages/1/cancel", headers={"Authorization": "Bearer " + token},
                    json={"keep_inbox": True})
    assert r.status_code == 200
    c = sqlite3.connect(path)
    assert c.execute("SELECT status FROM chat_turns WHERE id=5").fetchone()[0] == "cancelled"
    assert c.execute("SELECT type FROM chat_events WHERE turn_id=5").fetchone()[0] == "turn_end"
    c.close()


def test_list_inbox(tmp_path, monkeypatch):
    path = str(tmp_path / "i.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    _setup(path)
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE chat_inbox(id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id INTEGER, request_id TEXT, content TEXT, status TEXT, created_at TEXT)")
    c.execute("INSERT INTO chat_inbox(conversation_id,content,status) VALUES(1,'queued','queued')")
    c.commit(); c.close()
    app = FastAPI(); app.include_router(message_routes.router)
    client = TestClient(app)
    token = jwt.encode({"sub": "7"}, SECRET_KEY, algorithm="HS256")
    r = client.get("/messages/1/inbox", headers={"Authorization": "Bearer " + token})
    assert r.status_code == 200
    assert r.json()["items"][0]["content"] == "queued"


def test_protocol_canary(tmp_path, monkeypatch):
    path = str(tmp_path / "p.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    _setup(path)
    app = FastAPI(); app.include_router(message_routes.router)
    client = TestClient(app)
    token = jwt.encode({"sub": "7"}, SECRET_KEY, algorithm="HS256")
    monkeypatch.setenv("SASES_CHAT_EVENTS_USERS", "7")
    r = client.get("/messages/protocol", headers={"Authorization": "Bearer " + token})
    assert r.status_code == 200
    assert r.json()["protocol"] == "events"
    monkeypatch.setenv("SASES_CHAT_EVENTS_USERS", "8")
    r = client.get("/messages/protocol", headers={"Authorization": "Bearer " + token})
    assert r.json()["protocol"] == "legacy"
