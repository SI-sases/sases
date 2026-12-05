import sqlite3
import pytest

import core.db as db
from core import config
from core.services import group_task_service, hive_event_service


def _setup(tmp_path, monkeypatch):
    path = str(tmp_path / "task.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    conn = sqlite3.connect(path)
    conn.executescript("""
    CREATE TABLE users(id INTEGER PRIMARY KEY, sases_id TEXT, credits REAL DEFAULT 0);
    CREATE TABLE groups(id INTEGER PRIMARY KEY, global_group_id TEXT);
    CREATE TABLE group_members(id INTEGER PRIMARY KEY AUTOINCREMENT, group_id INTEGER, user_id INTEGER);
    CREATE TABLE group_tasks(id INTEGER PRIMARY KEY AUTOINCREMENT, group_id INTEGER, global_task_id TEXT,
      title TEXT, description TEXT, task_category TEXT, created_by INTEGER, reward_credits REAL,
      status TEXT, judging_deadline TEXT, origin_node TEXT);
    CREATE TABLE group_credit_log(id INTEGER PRIMARY KEY AUTOINCREMENT, group_id INTEGER, user_id INTEGER,
      amount REAL, tx_type TEXT, detail TEXT);
    CREATE TABLE group_messages(id INTEGER PRIMARY KEY AUTOINCREMENT, group_id INTEGER, sender_id INTEGER,
      content TEXT, message_type TEXT);
    INSERT INTO users(id,sases_id,credits) VALUES(1,'sases_a',100);
    INSERT INTO groups(id,global_group_id) VALUES(1,'g1');
    INSERT INTO group_members(group_id,user_id) VALUES(1,1);
    """)
    conn.commit(); conn.close()
    monkeypatch.setattr(config, "HIVE_NODE_ID", "n1")
    monkeypatch.setattr(config, "HIVE_MODE", "alert")


def test_task_publish_writes_outbox(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    ok, data = group_task_service.publish_task(1, 1, "t", "d", "text", 10)
    assert ok, data
    with db.db_cursor() as cur:
        cur.execute("SELECT COUNT(*) AS c FROM hive_outbox WHERE event_id LIKE 'group_task:%'")
        assert cur.fetchone()["c"] == 1


def test_task_publish_rolls_back_if_outbox_fails(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    def boom(*a, **k):
        raise RuntimeError("outbox down")
    monkeypatch.setattr(hive_event_service, "enqueue_cur", boom)
    with pytest.raises(RuntimeError):
        group_task_service.publish_task(1, 1, "t2", "d", "text", 10)
    with db.db_cursor() as cur:
        cur.execute("SELECT COUNT(*) AS c FROM group_tasks")
        assert cur.fetchone()["c"] == 0
