import sqlite3

import core.db as db
from core.services import group_service
from core.services import credit_ledger_service as ledger


def test_stake_and_withdraw_use_escrow(tmp_path, monkeypatch):
    path = str(tmp_path / "stake.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    conn = sqlite3.connect(path)
    conn.executescript("""
    CREATE TABLE users(id INTEGER PRIMARY KEY, credits REAL DEFAULT 0, username TEXT);
    CREATE TABLE groups(id INTEGER PRIMARY KEY, credits REAL DEFAULT 0, staked_credits REAL DEFAULT 0);
    CREATE TABLE group_members(id INTEGER PRIMARY KEY AUTOINCREMENT, group_id INTEGER, user_id INTEGER, role TEXT);
    CREATE TABLE group_stakes(id INTEGER PRIMARY KEY AUTOINCREMENT, group_id INTEGER, user_id INTEGER,
      amount REAL, status TEXT, created_at TEXT, withdrawn_at TEXT);
    CREATE TABLE group_credit_log(id INTEGER PRIMARY KEY AUTOINCREMENT, group_id INTEGER, user_id INTEGER,
      amount REAL, tx_type TEXT, detail TEXT);
    """)
    conn.execute("INSERT INTO users(id,credits,username) VALUES(1,100,'u1')")
    conn.execute("INSERT INTO groups(id,credits,staked_credits) VALUES(1,0,0)")
    conn.execute("INSERT INTO group_members(group_id,user_id,role) VALUES(1,1,'owner')")
    conn.commit(); conn.close()
    ok, data = group_service.stake_credits(1, 1, 20)
    assert ok, data
    assert ledger.get_balance("user:1") == 80
    assert ledger.get_balance("escrow:stake:1:1") == 20
    with db.db_cursor(commit=True) as cur:
        cur.execute("UPDATE group_stakes SET created_at='2020-01-01T00:00:00' WHERE id=1")
    ok, data = group_service.withdraw_stake(1, 1)
    assert ok, data
    assert ledger.get_balance("user:1") == 100
    assert ledger.get_balance("escrow:stake:1:1") == 0
