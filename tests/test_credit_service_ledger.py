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


def test_deduct_splits_pool_and_burn(tmp_path, monkeypatch):
    path = str(tmp_path / "credit2.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    conn = sqlite3.connect(path)
    conn.executescript("""
    CREATE TABLE users(id INTEGER PRIMARY KEY, credits REAL DEFAULT 0);
    CREATE TABLE contribution_log(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, action TEXT,
      event_type TEXT, points REAL, detail TEXT, created_at TEXT);
    CREATE TABLE credit_pool(id INTEGER PRIMARY KEY AUTOINCREMENT, amount REAL, source TEXT, created_at TEXT);
    """)
    conn.execute("INSERT INTO users(id,credits) VALUES(1,100)")
    conn.commit(); conn.close()
    credit_service.deduct_credits(1, 20, "test")
    assert ledger.get_balance("user:1") == 80
    assert ledger.get_balance("platform:pool") == 10
    assert ledger.get_balance("platform:burn") == 10

def test_local_transfer_uses_ledger(tmp_path, monkeypatch):
    path = str(tmp_path / "transfer.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    conn = sqlite3.connect(path)
    conn.executescript("""
    CREATE TABLE users(id INTEGER PRIMARY KEY, credits REAL DEFAULT 0);
    CREATE TABLE contribution_log(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, action TEXT,
      event_type TEXT, points REAL, detail TEXT, created_at TEXT);
    """)
    conn.execute("INSERT INTO users(id,credits) VALUES(1,100)")
    conn.execute("INSERT INTO users(id,credits) VALUES(2,0)")
    conn.commit(); conn.close()
    credit_service.transfer_local(1, 2, 10)
    assert ledger.get_balance("user:1") == 90
    assert ledger.get_balance("user:2") == 10
