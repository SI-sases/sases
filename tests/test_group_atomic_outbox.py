import sqlite3
import pytest

import core.db as db
from core import config
from core.services import group_service, hive_event_service


def _setup(tmp_path, monkeypatch):
    path = str(tmp_path / "group.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    conn = sqlite3.connect(path)
    conn.executescript("""
    CREATE TABLE users(id INTEGER PRIMARY KEY, credits REAL DEFAULT 0);
    CREATE TABLE groups(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, owner_id INTEGER, mode TEXT,
      global_group_id TEXT, origin_node TEXT);
    CREATE TABLE group_members(id INTEGER PRIMARY KEY AUTOINCREMENT, group_id INTEGER, user_id INTEGER,
      agent_id INTEGER, role TEXT, origin_node TEXT, user_sases_id TEXT);
    INSERT INTO users(id,credits) VALUES(1,0);
    """)
    conn.commit(); conn.close()
    monkeypatch.setattr(config, "HIVE_MODE", "alert")
    monkeypatch.setattr(config, "HIVE_NODE_ID", "n1")
    monkeypatch.setattr(config, "HIVE_PEERS", ["http://peer"])


def test_group_create_writes_outbox(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    gid = group_service.create_group("g", 1)
    with db.db_cursor() as cur:
        cur.execute("SELECT COUNT(*) AS c FROM hive_outbox WHERE event_id LIKE 'group:%'")
        assert cur.fetchone()["c"] == 1
    assert gid


def test_group_create_rolls_back_if_outbox_fails(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    def boom(*a, **k):
        raise RuntimeError("outbox down")
    monkeypatch.setattr(hive_event_service, "enqueue_cur", boom)
    with pytest.raises(RuntimeError):
        group_service.create_group("g2", 1)
    with db.db_cursor() as cur:
        cur.execute("SELECT COUNT(*) AS c FROM groups")
        assert cur.fetchone()["c"] == 0
