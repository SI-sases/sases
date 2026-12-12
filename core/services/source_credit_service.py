"""Source-credit accrual: 1 source credit per 1,000,000 consumed tokens."""
from __future__ import annotations

import os
import time
from core.db import db_cursor

TOKENS_PER_CREDIT = 1_000_000


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _account_age_days(user_id: int) -> float:
    from datetime import datetime
    with db_cursor() as cur:
        cur.execute("SELECT created_at FROM users WHERE id=?", (int(user_id),))
        r = cur.fetchone()
    if not r or not r["created_at"]:
        return 0.0
    try:
        created = datetime.fromisoformat(str(r["created_at"]).replace("Z", "+00:00")).replace(tzinfo=None)
        return max(0.0, (datetime.now() - created).total_seconds() / 86400.0)
    except Exception:
        return 0.0


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS source_credit_ledger (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                request_id TEXT NOT NULL UNIQUE,
                tokens INTEGER NOT NULL,
                reward INTEGER NOT NULL,
                origin_node TEXT,
                logical_clock INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS source_credit_vesting (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                request_id TEXT NOT NULL UNIQUE,
                reward INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                release_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                settled_at TEXT NOT NULL DEFAULT ''
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS source_credit_state (
                user_id INTEGER PRIMARY KEY,
                carry_tokens INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS user_compute_balance (
                user_id INTEGER PRIMARY KEY,
                balance INTEGER NOT NULL DEFAULT 0,
                total_purchased INTEGER NOT NULL DEFAULT 0,
                total_consumed INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS compute_transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                tx_type TEXT NOT NULL,
                amount INTEGER NOT NULL,
                balance_after INTEGER NOT NULL,
                service_key TEXT,
                detail TEXT,
                created_at TEXT NOT NULL
            )
            """
        )


def accrue(user_id: int, request_id: str, total_tokens: int, origin_node: str = "") -> dict:
    """Idempotently turn consumed tokens into source credits, carrying remainder."""
    ensure_schema()
    tokens = max(0, int(total_tokens or 0))
    rid = str(request_id or "").strip()
    if not rid or tokens <= 0:
        return {"ok": False, "reason": "missing_request_or_tokens", "reward": 0}
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT 1 FROM source_credit_ledger WHERE request_id=?", (rid,))
        if cur.fetchone():
            return {"ok": True, "duplicate": True, "reward": 0}
        cur.execute("SELECT carry_tokens FROM source_credit_state WHERE user_id=?", (int(user_id),))
        row = cur.fetchone()
        carry = int(row["carry_tokens"] if row else 0) + tokens
        reward = carry // TOKENS_PER_CREDIT
        carry = carry % TOKENS_PER_CREDIT
        cur.execute(
            "INSERT INTO source_credit_state(user_id,carry_tokens,updated_at) VALUES (?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET carry_tokens=excluded.carry_tokens, updated_at=excluded.updated_at",
            (int(user_id), carry, _now()),
        )
        cur.execute(
            "INSERT INTO source_credit_ledger(user_id,request_id,tokens,reward,origin_node,logical_clock,created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (int(user_id), rid, tokens, reward, str(origin_node or ""), 0, _now()),
        )
        vested = False
        if reward and _account_age_days(user_id) < 7:
            from datetime import datetime, timedelta
            release = (datetime.now() + timedelta(hours=24)).isoformat()
            cur.execute("INSERT INTO source_credit_vesting(user_id,request_id,reward,status,release_at,created_at) VALUES(?,?,?,?,?,?)",
                        (int(user_id), rid, int(reward), "pending", release, _now()))
            cur.execute("SELECT balance FROM user_compute_balance WHERE user_id=?", (int(user_id),))
            r = cur.fetchone()
            bal = int(r["balance"]) if r else 0
            vested = True
        elif reward:
            cur.execute(
                "INSERT INTO user_compute_balance(user_id,balance,updated_at) VALUES (?,?,?) "
                "ON CONFLICT(user_id) DO UPDATE SET balance=balance+excluded.balance, updated_at=excluded.updated_at",
                (int(user_id), reward, _now()),
            )
            cur.execute("SELECT balance FROM user_compute_balance WHERE user_id=?", (int(user_id),))
            bal = int(cur.fetchone()["balance"])
            cur.execute(
                "INSERT INTO compute_transactions(user_id,tx_type,amount,balance_after,detail,created_at) "
                "VALUES (?,?,?,?,?,?)",
                (int(user_id), "usage_reward", reward, bal,
                 f"{tokens} tokens", _now()),
            )
        else:
            cur.execute("SELECT balance FROM user_compute_balance WHERE user_id=?", (int(user_id),))
            r = cur.fetchone()
            bal = int(r["balance"]) if r else 0
        if reward and not vested:
            from .hive_event_service import enqueue_cur
            cur.execute("SELECT sases_id FROM users WHERE id=?", (int(user_id),))
            _row = cur.fetchone()
            _sases = _row["sases_id"] if _row else ""
            payload = {"user_id": int(user_id), "sases_id": _sases, "request_id": rid,
                       "tokens": int(tokens), "reward": int(reward), "origin_node": str(origin_node or ""),
                       "msg_id": "src-" + rid}
            eid = "source_credit:" + str(rid)
            enqueue_cur(cur, {"event_id": eid, "idempotency_key": eid, "origin_node": str(origin_node or ""),
                              "aggregate_type": "source_credit", "aggregate_id": str(rid),
                              "sequence": 0, "payload": payload})
    return {"ok": True, "reward": reward, "carry_tokens": carry, "balance": bal, "vested": vested}


def _enqueue_hive_sync(user_id: int, request_id: str, tokens: int, reward: int, origin_node: str) -> None:
    try:
        from .hive_event_service import enqueue
        _sases = ""
        with db_cursor() as _cur:
            _cur.execute("SELECT sases_id FROM users WHERE id=?", (int(user_id),))
            _row = _cur.fetchone()
            _sases = _row["sases_id"] if _row else ""
        payload = {"user_id": int(user_id), "sases_id": _sases, "request_id": request_id,
                   "tokens": int(tokens), "reward": int(reward), "origin_node": origin_node,
                   "msg_id": "src-" + request_id}
        eid = "source_credit:" + str(request_id)
        enqueue({"event_id": eid, "idempotency_key": eid, "origin_node": origin_node,
                 "aggregate_type": "source_credit", "aggregate_id": str(request_id),
                 "sequence": 0, "payload": payload})
    except Exception as exc:
        print("[source-credit] hive enqueue failed: " + str(exc))


def apply_remote(user_id: int, request_id: str, tokens: int, reward: int, origin_node: str = "", sases_id: str = "") -> dict:
    """Apply an already-computed reward from another node, idempotent by request_id."""
    ensure_schema()
    if sases_id:
        with db_cursor() as _uc:
            _uc.execute("SELECT id FROM users WHERE sases_id=?", (str(sases_id),))
            _urow = _uc.fetchone()
        if not _urow:
            _shadow = "remote_" + str(sases_id)[-6:]
            with db_cursor(commit=True) as _sc:
                _sc.execute("INSERT OR IGNORE INTO users (username,password_hash,sases_id,credits) VALUES(?, 'shadow', ?, 0)",
                            (_shadow, str(sases_id)))
            with db_cursor() as _uc2:
                _uc2.execute("SELECT id FROM users WHERE sases_id=?", (str(sases_id),))
                _urow = _uc2.fetchone()
        if _urow:
            user_id = int(_urow["id"])
    rid = str(request_id or "").strip()
    if not rid:
        return {"ok": False, "reason": "missing_request_id"}
    reward = max(0, int(reward or 0))
    tokens = max(0, int(tokens or 0))
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT 1 FROM source_credit_ledger WHERE request_id=?", (rid,))
        if cur.fetchone():
            return {"ok": True, "duplicate": True, "reward": 0}
        cur.execute(
            "INSERT INTO source_credit_ledger(user_id,request_id,tokens,reward,origin_node,created_at) "
            "VALUES (?,?,?,?,?,?)",
            (int(user_id), rid, tokens, reward, str(origin_node or ""), _now()),
        )
        if reward:
            cur.execute(
                "INSERT INTO user_compute_balance(user_id,balance,updated_at) VALUES (?,?,?) "
                "ON CONFLICT(user_id) DO UPDATE SET balance=balance+excluded.balance, updated_at=excluded.updated_at",
                (int(user_id), reward, _now()),
            )
            cur.execute("SELECT balance FROM user_compute_balance WHERE user_id=?", (int(user_id),))
            bal = int(cur.fetchone()["balance"])
            cur.execute(
                "INSERT INTO compute_transactions(user_id,tx_type,amount,balance_after,detail,created_at) "
                "VALUES (?,?,?,?,?,?)",
                (int(user_id), "usage_reward", reward, bal, "hive:" + str(tokens) + " tokens", _now()),
            )
        else:
            bal = 0
    return {"ok": True, "reward": reward, "balance": bal}


def balance(user_id: int) -> int:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT balance FROM user_compute_balance WHERE user_id=?", (int(user_id),))
        row = cur.fetchone()
        return int(row["balance"]) if row else 0


def progress(user_id: int) -> dict:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT carry_tokens FROM source_credit_state WHERE user_id=?", (int(user_id),))
        row = cur.fetchone()
        carry = int(row["carry_tokens"] if row else 0)
    return {"carry_tokens": carry, "tokens_per_credit": TOKENS_PER_CREDIT,
            "remaining_tokens": TOKENS_PER_CREDIT - carry}


def history(user_id: int, limit: int = 50) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT request_id,tokens,reward,origin_node,created_at FROM source_credit_ledger "
                    "WHERE user_id=? ORDER BY id DESC LIMIT ?", (int(user_id), int(limit)))
        return [dict(r) for r in cur.fetchall()]


def list_vesting(user_id: int, limit: int = 50) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM source_credit_vesting WHERE user_id=? ORDER BY id DESC LIMIT ?", (int(user_id), int(limit)))
        return [dict(r) for r in cur.fetchall()]


def settle_due(limit: int = 200) -> dict:
    ensure_schema()
    from datetime import datetime
    now = datetime.now().isoformat()
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT * FROM source_credit_vesting WHERE status='pending' AND release_at<=? ORDER BY id LIMIT ?", (now, int(limit)))
        rows = cur.fetchall()
        settled = 0
        for r in rows:
            reward = int(r["reward"])
            if reward <= 0:
                continue
            cur.execute("INSERT INTO user_compute_balance(user_id,balance,updated_at) VALUES (?,?,?) ON CONFLICT(user_id) DO UPDATE SET balance=balance+excluded.balance, updated_at=excluded.updated_at", (int(r["user_id"]), reward, now))
            cur.execute("SELECT balance FROM user_compute_balance WHERE user_id=?", (int(r["user_id"]),))
            bal = int(cur.fetchone()["balance"])
            cur.execute("INSERT INTO compute_transactions(user_id,tx_type,amount,balance_after,detail,created_at) VALUES (?,?,?,?,?,?)", (int(r["user_id"]), "vesting_release", reward, bal, "source vesting", now))
            cur.execute("UPDATE source_credit_vesting SET status='settled',settled_at=? WHERE id=?", (now, int(r["id"])))
            settled += 1
    return {"settled": settled}
