"""Escrow lifecycle for a future cross-node credit transfer.

This service deliberately does not send network events. It provides the
accounting half: hold, ack-settle, timeout-refund, all idempotent.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from ..db import db_cursor

def _ledger():
    from . import credit_ledger_service as mod
    return mod



def _ensure(cur):
    cur.execute("""CREATE TABLE IF NOT EXISTS cross_node_transfers (
        tx_id TEXT PRIMARY KEY,
        sender_user_id INTEGER NOT NULL,
        sender_sases TEXT NOT NULL DEFAULT '',
        target_sases TEXT NOT NULL,
        amount REAL NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        idempotency_key TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL)""")
    cur.execute("PRAGMA table_info(cross_node_transfers)")
    cols = {r["name"] for r in cur.fetchall()}
    if "idempotency_key" not in cols:
        cur.execute("ALTER TABLE cross_node_transfers ADD COLUMN idempotency_key TEXT NOT NULL DEFAULT ''")


def create(sender_user_id: int, sender_sases: str, target_sases: str, amount: float, idempotency_key: str = "") -> dict:
    amount = float(amount)
    if amount <= 0:
        raise ValueError("amount must be positive")
    if not target_sases:
        raise ValueError("target_sases required")
    tx_id = "xt_" + uuid.uuid4().hex
    now = datetime.now().isoformat()
    with db_cursor(commit=True) as cur:
        _ensure(cur)
        if idempotency_key:
            cur.execute("SELECT * FROM cross_node_transfers WHERE idempotency_key=?", (str(idempotency_key),))
            existing = cur.fetchone()
            if existing:
                return {"ok": True, "duplicate": True, "tx_id": existing["tx_id"], "status": existing["status"], "amount": existing["amount"]}
        _ledger().ensure_user_account_cur(cur, sender_user_id)
        _ledger().hold_cur(cur, "user:" + str(sender_user_id), "escrow:transfer:" + tx_id,
                         amount, "cross_transfer", tx_id, tx_id + ":hold")
        _ledger().sync_user_projection_cur(cur, sender_user_id)
        cur.execute("""INSERT INTO cross_node_transfers(tx_id,sender_user_id,sender_sases,target_sases,
            amount,status,idempotency_key,created_at,updated_at) VALUES(?,?,?,?,?,'pending',?,?,?)""",
                    (tx_id, int(sender_user_id), str(sender_sases or ""), str(target_sases), amount, str(idempotency_key or ""), now, now))
    return {"ok": True, "tx_id": tx_id, "status": "pending", "amount": amount}


def ack(tx_id: str) -> dict:
    now = datetime.now().isoformat()
    with db_cursor(commit=True) as cur:
        _ensure(cur)
        cur.execute("SELECT * FROM cross_node_transfers WHERE tx_id=?", (str(tx_id),))
        row = cur.fetchone()
        if not row:
            return {"ok": False, "error": "not found"}
        if row["status"] == "settled":
            return {"ok": True, "duplicate": True, "status": "settled"}
        if row["status"] != "pending":
            return {"ok": False, "error": "invalid status " + str(row["status"])}
        _ledger().settle_cur(cur, "escrow:transfer:" + str(tx_id), "platform:clearing",
                           float(row["amount"]), "cross_transfer", str(tx_id), str(tx_id) + ":ack")
        cur.execute("UPDATE cross_node_transfers SET status='settled',updated_at=? WHERE tx_id=?", (now, str(tx_id)))
    return {"ok": True, "status": "settled"}


def refund(tx_id: str) -> dict:
    now = datetime.now().isoformat()
    with db_cursor(commit=True) as cur:
        _ensure(cur)
        cur.execute("SELECT * FROM cross_node_transfers WHERE tx_id=?", (str(tx_id),))
        row = cur.fetchone()
        if not row:
            return {"ok": False, "error": "not found"}
        if row["status"] == "refunded":
            return {"ok": True, "duplicate": True, "status": "refunded"}
        if row["status"] != "pending":
            return {"ok": False, "error": "invalid status " + str(row["status"])}
        _ledger().refund_cur(cur, "escrow:transfer:" + str(tx_id), "user:" + str(row["sender_user_id"]),
                           float(row["amount"]), "cross_transfer", str(tx_id), str(tx_id) + ":refund")
        _ledger().sync_user_projection_cur(cur, int(row["sender_user_id"]))
        cur.execute("UPDATE cross_node_transfers SET status='refunded',updated_at=? WHERE tx_id=?", (now, str(tx_id)))
    return {"ok": True, "status": "refunded"}


def get(tx_id: str) -> dict | None:
    with db_cursor() as cur:
        _ensure(cur)
        cur.execute("SELECT * FROM cross_node_transfers WHERE tx_id=?", (str(tx_id),))
        row = cur.fetchone()
        return dict(row) if row else None


def list_for_user(user_id: int, limit: int = 50) -> list[dict]:
    with db_cursor() as cur:
        _ensure(cur)
        cur.execute("SELECT * FROM cross_node_transfers WHERE sender_user_id=? ORDER BY rowid DESC LIMIT ?",
                    (int(user_id), min(max(1, int(limit)), 200)))
        return [dict(r) for r in cur.fetchall()]


def list_all(status: str = "", limit: int = 100) -> list[dict]:
    with db_cursor() as cur:
        _ensure(cur)
        if status:
            cur.execute("SELECT * FROM cross_node_transfers WHERE status=? ORDER BY rowid DESC LIMIT ?",
                        (str(status), min(max(1, int(limit)), 500)))
        else:
            cur.execute("SELECT * FROM cross_node_transfers ORDER BY rowid DESC LIMIT ?",
                        (min(max(1, int(limit)), 500),))
        return [dict(r) for r in cur.fetchall()]