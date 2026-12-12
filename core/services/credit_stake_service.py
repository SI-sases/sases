"""Credit stake lifecycle: hold, release, slash."""
from __future__ import annotations

import json
import secrets
import time
from datetime import datetime, timedelta

from core.db import db_cursor
from core.services import credit_ledger_service as ledger


def _now() -> str:
    return datetime.now().isoformat()


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS credit_stakes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                stake_id TEXT UNIQUE NOT NULL,
                user_id INTEGER NOT NULL,
                node_uid TEXT NOT NULL DEFAULT '',
                amount REAL NOT NULL,
                locked_until TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'locked',
                created_at TEXT NOT NULL,
                released_at TEXT NOT NULL DEFAULT '',
                reason TEXT NOT NULL DEFAULT ''
            )
        """)


def _row(r) -> dict:
    return dict(r)


def create(user_id: int, amount: float, duration_days: int = 30, node_uid: str = "", reason: str = "") -> dict:
    ensure_schema()
    amount = float(amount)
    days = int(duration_days or 30)
    if amount <= 0:
        raise ValueError("amount must be positive")
    if days < 1 or days > 3650:
        raise ValueError("invalid duration")
    stake_id = "stk_" + secrets.token_hex(10)
    locked_until = (datetime.now() + timedelta(days=days)).isoformat()
    with db_cursor(commit=True) as cur:
        ledger.ensure_user_account_cur(cur, user_id)
        ledger.hold_cur(cur, "user:" + str(int(user_id)), "stake:" + stake_id, amount,
                        "stake_hold", stake_id, "stake:create:" + stake_id)
        ledger.sync_user_projection_cur(cur, int(user_id))
        cur.execute("INSERT INTO credit_stakes(stake_id,user_id,node_uid,amount,locked_until,status,created_at,reason) VALUES(?,?,?,?,?,?,?,?)",
                    (stake_id, int(user_id), node_uid or "", amount, locked_until, "locked", _now(), reason or ""))
    return get(user_id, stake_id) or {}


def get(user_id: int, stake_id: str) -> dict | None:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM credit_stakes WHERE stake_id=? AND user_id=?", (stake_id, int(user_id)))
        r = cur.fetchone()
        return _row(r) if r else None


def list_user(user_id: int, limit: int = 50) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM credit_stakes WHERE user_id=? ORDER BY id DESC LIMIT ?", (int(user_id), int(limit)))
        return [_row(r) for r in cur.fetchall()]


def release(user_id: int, stake_id: str) -> dict:
    ensure_schema()
    s = get(user_id, stake_id)
    if not s:
        raise KeyError("stake not found")
    if s["status"] != "locked":
        raise ValueError("stake is not locked")
    if datetime.fromisoformat(s["locked_until"]) > datetime.now():
        raise ValueError("stake is still locked")
    with db_cursor(commit=True) as cur:
        ledger.settle_cur(cur, "stake:" + stake_id, "user:" + str(int(user_id)), float(s["amount"]),
                          "stake_release", stake_id, "stake:release:" + stake_id)
        ledger.sync_user_projection_cur(cur, int(user_id))
        cur.execute("UPDATE credit_stakes SET status='released',released_at=? WHERE stake_id=?", (_now(), stake_id))
    return get(user_id, stake_id) or {}


def slash(stake_id: str, reason: str = "") -> dict:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM credit_stakes WHERE stake_id=?", (stake_id,))
        r = cur.fetchone()
    if not r:
        raise KeyError("stake not found")
    s = _row(r)
    if s["status"] != "locked":
        raise ValueError("stake is not locked")
    with db_cursor(commit=True) as cur:
        ledger.settle_cur(cur, "stake:" + stake_id, "platform:pool", float(s["amount"]),
                          "stake_slash", stake_id, "stake:slash:" + stake_id)
        cur.execute("UPDATE credit_stakes SET status='slashed',released_at=?,reason=? WHERE stake_id=?", (_now(), reason or s.get("reason", ""), stake_id))
    return s
