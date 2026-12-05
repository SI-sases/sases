import sqlite3

import core.db as db
from core.services import group_task_service
from core.services import credit_ledger_service as ledger


def _setup(tmp_path, monkeypatch):
    path = str(tmp_path / "task.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    conn = sqlite3.connect(path)
    conn.executescript("""
    CREATE TABLE users(id INTEGER PRIMARY KEY, credits REAL DEFAULT 0);
    CREATE TABLE groups(id INTEGER PRIMARY KEY, credits REAL DEFAULT 0, global_group_id TEXT);
    CREATE TABLE group_members(id INTEGER PRIMARY KEY AUTOINCREMENT, group_id INTEGER, user_id INTEGER);
    CREATE TABLE group_tasks(id INTEGER PRIMARY KEY AUTOINCREMENT, group_id INTEGER, global_task_id TEXT,
      title TEXT, description TEXT, task_category TEXT, created_by INTEGER, reward_credits REAL,
      status TEXT, judging_deadline TEXT, origin_node TEXT, selected_submission_id INTEGER, reject_reason TEXT);
    CREATE TABLE group_task_submissions(id INTEGER PRIMARY KEY AUTOINCREMENT, task_id INTEGER,
      global_submission_id TEXT, submitted_by INTEGER, agent_id TEXT, content TEXT, content_type TEXT);
    CREATE TABLE group_credit_log(id INTEGER PRIMARY KEY AUTOINCREMENT, group_id INTEGER, user_id INTEGER,
      amount REAL, tx_type TEXT, detail TEXT);
    CREATE TABLE group_messages(id INTEGER PRIMARY KEY AUTOINCREMENT, group_id INTEGER, sender_id INTEGER,
      content TEXT, message_type TEXT);
    CREATE TABLE knowledge_docs(id INTEGER PRIMARY KEY AUTOINCREMENT, scope TEXT, group_id INTEGER,
      title TEXT, content TEXT, category TEXT, tags TEXT, source_type TEXT, source_id TEXT,
      contributor_id INTEGER, visibility TEXT);
    """)
    conn.execute("INSERT INTO users(id,credits) VALUES(1,100)")
    conn.execute("INSERT INTO users(id,credits) VALUES(2,0)")
    conn.execute("INSERT INTO groups(id,credits,global_group_id) VALUES(1,0,'g1')")
    conn.execute("INSERT INTO group_members(group_id,user_id) VALUES(1,1)")
    conn.execute("INSERT INTO group_members(group_id,user_id) VALUES(1,2)")
    conn.commit(); conn.close()


def test_publish_and_select_use_ledger(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    ok, data = group_task_service.publish_task(1, 1, "提测", "desc", "general", 100)
    assert ok, data
    task_id = data["task_id"]
    assert ledger.get_balance("user:1") == 0
    assert ledger.get_balance("escrow:task:" + str(task_id)) == 100
    ok, sub = group_task_service.submit_solution(task_id, 2, "", "答案")
    assert ok, sub
    ok, result = group_task_service.select_winner(task_id, 1, sub["submission_id"])
    assert ok, result
    assert ledger.get_balance("user:2") == 95
    assert ledger.get_balance("group:1") == 5
    assert ledger.get_balance("escrow:task:" + str(task_id)) == 0
