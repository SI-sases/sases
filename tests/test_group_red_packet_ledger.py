import sqlite3

import core.db as db
from core.services import group_red_packet_service as red
from core.services import credit_ledger_service as ledger


def _setup(tmp_path, monkeypatch):
    path = str(tmp_path / "red.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    conn = sqlite3.connect(path)
    conn.executescript("""
    CREATE TABLE users(id INTEGER PRIMARY KEY, credits REAL DEFAULT 0, username TEXT);
    CREATE TABLE groups(id INTEGER PRIMARY KEY, credits REAL DEFAULT 0, owner_id INTEGER);
    CREATE TABLE group_members(id INTEGER PRIMARY KEY AUTOINCREMENT, group_id INTEGER, user_id INTEGER);
    CREATE TABLE group_red_packets(id INTEGER PRIMARY KEY AUTOINCREMENT, group_id INTEGER, sender_id INTEGER,
      source_type TEXT, total_amount REAL, total_count INTEGER, claimed_count INTEGER DEFAULT 0,
      remaining_amount REAL, message TEXT, status TEXT, expires_at TEXT, packet_type TEXT, created_at TEXT);
    CREATE TABLE group_red_packet_claims(id INTEGER PRIMARY KEY AUTOINCREMENT, packet_id INTEGER, user_id INTEGER, amount REAL, claimed_at TEXT);
    CREATE TABLE group_messages(id INTEGER PRIMARY KEY AUTOINCREMENT, group_id INTEGER, sender_id INTEGER, content TEXT, message_type TEXT, related_id INTEGER);
    CREATE TABLE group_credit_log(id INTEGER PRIMARY KEY AUTOINCREMENT, group_id INTEGER, user_id INTEGER, amount REAL, tx_type TEXT, detail TEXT);
    """)
    conn.execute("INSERT INTO users(id,credits,username) VALUES(1,100,'u1')")
    conn.execute("INSERT INTO users(id,credits,username) VALUES(2,0,'u2')")
    conn.execute("INSERT INTO groups(id,credits,owner_id) VALUES(1,0,1)")
    conn.execute("INSERT INTO group_members(group_id,user_id) VALUES(1,1)")
    conn.execute("INSERT INTO group_members(group_id,user_id) VALUES(1,2)")
    conn.commit(); conn.close()


def test_red_packet_claim_uses_escrow(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    ok, data = red.create_packet(1, 1, 10, 2, "test")
    assert ok, data
    pid = data["packet_id"]
    assert ledger.get_balance("user:1") == 90
    assert ledger.get_balance("escrow:red_packet:" + str(pid)) == 10
    ok, claim = red.claim_packet(pid, 2)
    assert ok, claim
    assert claim["amount"] > 0
    assert abs(ledger.get_balance("user:2") - claim["amount"]) < 0.001
    assert abs(ledger.get_balance("escrow:red_packet:" + str(pid)) - round(10 - claim["amount"], 2)) < 0.001
