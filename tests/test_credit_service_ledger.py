import sqlite3

import core.db as db
from core.services import credit_service
from core.services import credit_ledger_service as ledger


def test_manual_credit_uses_ledger(tmp_path, monkeypatch):
    path = str(tmp_path / "credit.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    conn = sqlite3.connect(path)
    conn.executescript("""
    CREATE TABLE users(id INTEGER PRIMARY KEY, credits REAL DEFAULT 0);
    CREATE TABLE contribution_log(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, action TEXT,
      event_type TEXT, points REAL, detail TEXT, created_at TEXT);
    """)
    conn.execute("INSERT INTO users(id,credits) VALUES(1,10)")
    conn.commit(); conn.close()
    assert credit_service.add_credit(1, 50, "bonus")
    assert ledger.get_balance("user:1") == 60
    assert credit_service.add_credit(1, -20, "deduct")
    assert ledger.get_balance("user:1") == 40
