import sqlite3

import core.db as db
from core import client_ops


def _setup(tmp_path, monkeypatch):
    path = str(tmp_path / "ops.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    conn = sqlite3.connect(path)
    conn.executescript("""
    CREATE TABLE client_operations(
      id INTEGER PRIMARY KEY AUTOINCREMENT, node_id TEXT, action TEXT, payload TEXT,
      status TEXT, requested_by INTEGER, created_at TEXT, attempts INTEGER,
      idempotency_key TEXT, started_at TEXT, finished_at TEXT, lease_until TEXT, result TEXT);
    """)
    conn.commit(); conn.close()


def test_enqueue_claim_complete(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    op = client_ops.enqueue("gz-1", "status", {"x": 1}, requested_by=1)
    assert op["status"] == "pending"
    claimed = client_ops.claim_next("gz-1")
    assert claimed["action"] == "status"
    assert claimed["payload"] == {"x": 1}
    assert client_ops.complete(claimed["id"], "done", {"ok": True})
    assert client_ops.list_operations("gz-1")[0]["status"] == "done"


def test_enqueue_is_idempotent(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    a = client_ops.enqueue("gz-1", "status", {}, idempotency_key="same")
    b = client_ops.enqueue("gz-1", "status", {}, idempotency_key="same")
    assert a["id"] == b["id"]
    assert len(client_ops.list_operations("gz-1")) == 1


def test_claim_is_node_scoped(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    client_ops.enqueue("gz-1", "status", {})
    assert client_ops.claim_next("other") is None


def test_arbitrary_action_is_rejected(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    import pytest
    with pytest.raises(client_ops.ClientOpsError):
        client_ops.enqueue("gz-1", "shell", {"cmd": "whoami"})
