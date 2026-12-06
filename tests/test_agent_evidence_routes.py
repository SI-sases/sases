import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient
from jose import jwt

import core.db as db
from core.auth_service import SECRET_KEY
from core.api_routes import agent_evidence_routes as routes


def _setup(path):
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE users(id INTEGER PRIMARY KEY, is_admin INTEGER DEFAULT 0);
    CREATE TABLE agent_evidence(id INTEGER PRIMARY KEY AUTOINCREMENT, schema_version INTEGER, child_run_id TEXT,
      run_id INTEGER, role TEXT, task_type TEXT, status TEXT, success INTEGER, duration_ms INTEGER,
      tool_calls INTEGER, tool_errors INTEGER, tokens INTEGER, artifacts TEXT, failure_type TEXT,
      summary TEXT, root_cause TEXT, score INTEGER, created_at TEXT);
    CREATE TABLE agent_experiments(id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT, task_type TEXT,
      control_prompt TEXT, candidate_prompt TEXT, status TEXT DEFAULT 'running', created_at TEXT, stopped_at TEXT);
    CREATE TABLE agent_experiment_runs(id INTEGER PRIMARY KEY AUTOINCREMENT, experiment_id INTEGER, arm TEXT,
      run_id INTEGER, success INTEGER, score INTEGER, tokens INTEGER, duration_ms INTEGER, created_at TEXT);
    INSERT INTO users(id,is_admin) VALUES(1,1),(2,0);
    """)
    c.commit(); c.close()


def _client():
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def test_admin_evidence_report(tmp_path, monkeypatch):
    path = str(tmp_path / "e.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    _setup(path)
    c = _client()
    token = jwt.encode({"sub": "1"}, SECRET_KEY, algorithm="HS256")
    r = c.get("/agent/evidence/report", headers={"Authorization": "Bearer " + token})
    assert r.status_code == 200
    assert r.json()["report"] == []
    token2 = jwt.encode({"sub": "2"}, SECRET_KEY, algorithm="HS256")
    assert c.get("/agent/evidence", headers={"Authorization": "Bearer " + token2}).status_code == 403


def test_admin_experiment_api(tmp_path, monkeypatch):
    path = str(tmp_path / "x.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    _setup(path)
    c = _client()
    token = jwt.encode({"sub": "1"}, SECRET_KEY, algorithm="HS256")
    h = {"Authorization": "Bearer " + token}
    r = c.post("/agent/experiments", headers=h, json={"role": "coder", "task_type": "bugfix",
                                                       "control_prompt": "a", "candidate_prompt": "b"})
    assert r.status_code == 200
    eid = r.json()["id"]
    assert c.get("/agent/experiments", headers=h).json()["items"][0]["id"] == eid
    assert c.get(f"/agent/experiments/{eid}/report", headers=h).status_code == 200
    assert c.post("/agent/experiments/stop", headers=h, json={"experiment_id": eid}).json()["stopped"] is True
