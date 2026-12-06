import sqlite3
import time

from fastapi import FastAPI
from fastapi.testclient import TestClient
from jose import jwt

import core.db as db
from core.auth_service import SECRET_KEY
from core.api_routes import message_routes
from core.services.message import send as message_send


def _setup(path):
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE conversations(id INTEGER PRIMARY KEY, user_id INTEGER, agent_id TEXT);
    INSERT INTO conversations(id,user_id,agent_id) VALUES(1,7,'coder');
    CREATE TABLE chat_turns(id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id INTEGER, user_id INTEGER,
      status TEXT, request_id TEXT, created_at TEXT, started_at TEXT, finished_at TEXT);
    CREATE TABLE chat_events(id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id INTEGER, turn_id INTEGER,
      seq INTEGER, type TEXT, payload_json TEXT, created_at TEXT);
    CREATE UNIQUE INDEX idx_chat_events_seq ON chat_events(conversation_id, seq);
    CREATE TABLE chat_inbox(id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id INTEGER, request_id TEXT,
      content TEXT, sender_agent_id TEXT, msg_type TEXT, permissions_json TEXT, status TEXT,
      created_at TEXT, claimed_at TEXT, UNIQUE(conversation_id, request_id));
    """)
    c.commit(); c.close()


def test_accept_prompt_runs_background(tmp_path, monkeypatch):
    path = str(tmp_path / "p.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    _setup(path)

    async def fake_send(**kwargs):
        return {"assistant_reply": "ok"}

    monkeypatch.setattr(message_send, "send_message", fake_send, raising=False)
    app = FastAPI()
    app.include_router(message_routes.router)
    client = TestClient(app)
    token = jwt.encode({"sub": "7"}, SECRET_KEY, algorithm="HS256")
    r = client.post("/messages/1/prompts", headers={"Authorization": "Bearer " + token},
                    json={"content": "hi"})
    assert r.status_code == 200
    assert r.json()["accepted"] is True
    for _ in range(50):
        c = sqlite3.connect(path)
        row = c.execute("SELECT type FROM chat_events ORDER BY seq").fetchall()
        c.close()
        if any(x[0] == "final" for x in row):
            break
        time.sleep(0.05)
    assert [x[0] for x in row] == ["user", "final"]


def test_single_writer(tmp_path, monkeypatch):
    import asyncio
    path = str(tmp_path / "w.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    _setup(path)

    async def slow_send(**kwargs):
        await asyncio.sleep(0.5)
        return {"assistant_reply": "ok"}

    monkeypatch.setattr(message_send, "send_message", slow_send, raising=False)
    app = FastAPI(); app.include_router(message_routes.router)
    client = TestClient(app)
    token = jwt.encode({"sub": "7"}, SECRET_KEY, algorithm="HS256")
    h = {"Authorization": "Bearer " + token}
    assert client.post("/messages/1/prompts", headers=h, json={"content": "a"}).status_code == 200
    r2 = client.post("/messages/1/prompts", headers=h, json={"content": "b"})
    assert r2.status_code == 200
    assert r2.json()["status"] == "queued"


def test_prompt_idempotent(tmp_path, monkeypatch):
    path = str(tmp_path / "i.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    _setup(path)

    async def fake_send(**kwargs):
        return {"assistant_reply": "ok"}

    monkeypatch.setattr(message_send, "send_message", fake_send, raising=False)
    app = FastAPI(); app.include_router(message_routes.router)
    client = TestClient(app)
    token = jwt.encode({"sub": "7"}, SECRET_KEY, algorithm="HS256")
    h = {"Authorization": "Bearer " + token}
    a = client.post("/messages/1/prompts", headers=h, json={"content": "a", "request_id": "r1"})
    b = client.post("/messages/1/prompts", headers=h, json={"content": "a", "request_id": "r1"})
    assert a.status_code == 200 and b.status_code == 200
    assert a.json()["turn_id"] == b.json()["turn_id"]


def test_queue_drain(tmp_path, monkeypatch):
    import asyncio
    import json
    path = str(tmp_path / "q.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    _setup(path)

    async def fake_send(**kwargs):
        await asyncio.sleep(0.05)
        return {"assistant_reply": "ok"}

    monkeypatch.setattr(message_send, "send_message", fake_send, raising=False)
    from core.services import chat_turn_runner

    async def scenario():
        chat_turn_runner.start_turn(1, 7, "coder", "first")
        c = sqlite3.connect(path)
        c.execute("INSERT INTO chat_inbox(conversation_id,request_id,content,status) VALUES(1,'r2','second','queued')")
        c.commit(); c.close()
        for _ in range(100):
            await asyncio.sleep(0.05)
            c = sqlite3.connect(path)
            finals = c.execute("SELECT count(*) FROM chat_events WHERE type='final'").fetchone()[0]
            c.close()
            if finals >= 2:
                return finals
        return finals

    assert asyncio.run(scenario()) >= 2
