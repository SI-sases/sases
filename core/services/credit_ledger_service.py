"""Double-entry credit ledger.

This is the authoritative accounting primitive. Business code must move value
through post_transfer/hold/settle/refund instead of updating users.credits
directly.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime

from ..db import db_cursor


def _ensure(cur):
    cur.execute("""CREATE TABLE IF NOT EXISTS credit_accounts (
        account TEXT PRIMARY KEY,
        asset_type TEXT NOT NULL DEFAULT 'credits',
        balance REAL NOT NULL DEFAULT 0,
        updated_at TEXT NOT NULL)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS credit_ledger (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        transaction_id TEXT NOT NULL UNIQUE,
        idempotency_key TEXT NOT NULL UNIQUE,
        business_type TEXT NOT NULL,
        business_id TEXT NOT NULL DEFAULT '',
        from_account TEXT NOT NULL,
        to_account TEXT NOT NULL,
        amount REAL NOT NULL,
        asset_type TEXT NOT NULL DEFAULT 'credits',
        detail TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        seq INTEGER,
        prev_hash TEXT,
        hash TEXT)""")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_credit_ledger_business ON credit_ledger(business_type,business_id)")
    cur.execute("PRAGMA table_info(credit_ledger)")
    _cols = {r[1] for r in cur.fetchall()}
    for _col, _decl in (("seq", "INTEGER"), ("prev_hash", "TEXT"), ("hash", "TEXT")):
        if _col not in _cols:
            cur.execute(f"ALTER TABLE credit_ledger ADD COLUMN {_col} {_decl}")


def _account(cur, key: str, asset_type: str = "credits"):
    cur.execute("INSERT OR IGNORE INTO credit_accounts(account,asset_type,balance,updated_at) VALUES(?,?,0,?)",
                (key, asset_type, datetime.now().isoformat()))
    cur.execute("SELECT balance FROM credit_accounts WHERE account=?", (key,))
    return float(cur.fetchone()["balance"] or 0)


def post_transfer_cur(cur, from_account: str, to_account: str, amount: float,
                      business_type: str, business_id: str = "",
                      idempotency_key: str = "", asset_type: str = "credits",
                      detail: str = "") -> dict:
    """Post a transfer using the caller's transaction cursor."""
    amount = float(amount)
    if amount <= 0:
        raise ValueError("amount must be positive")
    if from_account == to_account:
        raise ValueError("from and to accounts must differ")
    key = idempotency_key or ("auto:" + uuid.uuid4().hex)
    txid = "tx_" + uuid.uuid4().hex
    now = datetime.now().isoformat()
    _ensure(cur)
    cur.execute("SELECT transaction_id FROM credit_ledger WHERE idempotency_key=?", (key,))
    row = cur.fetchone()
    if row:
        return {"ok": True, "duplicate": True, "transaction_id": row["transaction_id"]}
    from_bal = _account(cur, from_account, asset_type)
    to_bal = _account(cur, to_account, asset_type)
    system_source = from_account.startswith("mint:") or from_account.startswith("external:")
    if not system_source and from_bal + 1e-9 < amount:
        raise ValueError("insufficient funds")
    cur.execute("UPDATE credit_accounts SET balance=?,updated_at=? WHERE account=?",
                (from_bal - amount, now, from_account))
    cur.execute("UPDATE credit_accounts SET balance=?,updated_at=? WHERE account=?",
                (to_bal + amount, now, to_account))
    cur.execute("SELECT seq,hash FROM credit_ledger ORDER BY seq DESC,id DESC LIMIT 1")
    _last = cur.fetchone()
    _seq = int((_last["seq"] if _last and _last["seq"] is not None else 0) or 0) + 1
    _prev = (_last["hash"] if _last else "") or ""
    import hashlib as _hashlib
    _payload = "|".join([str(_prev), txid, from_account, to_account, str(amount), key])
    _hash = _hashlib.sha256(_payload.encode("utf-8")).hexdigest()
    cur.execute("""INSERT INTO credit_ledger(transaction_id,idempotency_key,business_type,business_id,
        from_account,to_account,amount,asset_type,detail,created_at,seq,prev_hash,hash)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (txid, key, business_type, business_id, from_account, to_account,
                 amount, asset_type, detail[:1000], now, _seq, _prev, _hash))
    return {"ok": True, "duplicate": False, "transaction_id": txid,
            "from_balance": from_bal - amount, "to_balance": to_bal + amount}


def post_transfer(from_account: str, to_account: str, amount: float,
                  business_type: str, business_id: str = "",
                  idempotency_key: str = "", asset_type: str = "credits",
                  detail: str = "") -> dict:
    with db_cursor(commit=True) as cur:
        return post_transfer_cur(cur, from_account, to_account, amount, business_type,
                                 business_id, idempotency_key, asset_type, detail)

def get_balance(account: str, asset_type: str = "credits") -> float:
    with db_cursor() as cur:
        _ensure(cur)
        cur.execute("SELECT balance FROM credit_accounts WHERE account=?", (account,))
        row = cur.fetchone()
        return float(row["balance"] or 0) if row else 0.0


def history(account: str, limit: int = 50) -> list[dict]:
    with db_cursor() as cur:
        _ensure(cur)
        cur.execute("""SELECT * FROM credit_ledger WHERE from_account=? OR to_account=?
                       ORDER BY id DESC LIMIT ?""", (account, account, int(limit)))
        return [dict(r) for r in cur.fetchall()]


def hold(owner_account: str, escrow_account: str, amount: float,
         business_type: str, business_id: str, idempotency_key: str = "",
         asset_type: str = "credits") -> dict:
    """Move owner funds into an escrow account for a business action."""
    return post_transfer(owner_account, escrow_account, amount, business_type,
                         business_id, idempotency_key, asset_type, "hold")


def settle(escrow_account: str, to_account: str, amount: float,
           business_type: str, business_id: str, idempotency_key: str = "",
           asset_type: str = "credits") -> dict:
    """Release escrowed funds to a payee exactly once."""
    return post_transfer(escrow_account, to_account, amount, business_type,
                         business_id, idempotency_key, asset_type, "settle")


def refund(escrow_account: str, to_account: str, amount: float,
           business_type: str, business_id: str, idempotency_key: str = "",
           asset_type: str = "credits") -> dict:
    """Return escrowed funds to the payer exactly once."""
    return post_transfer(escrow_account, to_account, amount, business_type,
                         business_id, idempotency_key, asset_type, "refund")


def hold_cur(cur, owner_account: str, escrow_account: str, amount: float,
             business_type: str, business_id: str, idempotency_key: str = "",
             asset_type: str = "credits") -> dict:
    return post_transfer_cur(cur, owner_account, escrow_account, amount, business_type,
                             business_id, idempotency_key, asset_type, "hold")


def settle_cur(cur, escrow_account: str, to_account: str, amount: float,
               business_type: str, business_id: str, idempotency_key: str = "",
               asset_type: str = "credits") -> dict:
    return post_transfer_cur(cur, escrow_account, to_account, amount, business_type,
                             business_id, idempotency_key, asset_type, "settle")


def refund_cur(cur, escrow_account: str, to_account: str, amount: float,
               business_type: str, business_id: str, idempotency_key: str = "",
               asset_type: str = "credits") -> dict:
    return post_transfer_cur(cur, escrow_account, to_account, amount, business_type,
                             business_id, idempotency_key, asset_type, "refund")


def ensure_user_account_cur(cur, user_id: int, asset_type: str = "credits") -> str:
    """Create the user's ledger account from the current users.credits projection."""
    account = "user:" + str(int(user_id))
    _ensure(cur)
    cur.execute("SELECT 1 FROM credit_accounts WHERE account=?", (account,))
    if cur.fetchone():
        return account
    cur.execute("SELECT credits FROM users WHERE id=?", (int(user_id),))
    row = cur.fetchone()
    balance = float(row["credits"] or 0) if row else 0.0
    cur.execute("INSERT OR IGNORE INTO credit_accounts(account,asset_type,balance,updated_at) VALUES(?,?,?,?)",
                (account, asset_type, balance, datetime.now().isoformat()))
    return account


def ensure_group_account_cur(cur, group_id: int, asset_type: str = "credits") -> str:
    account = "group:" + str(int(group_id))
    _ensure(cur)
    cur.execute("SELECT 1 FROM credit_accounts WHERE account=?", (account,))
    if cur.fetchone():
        return account
    cur.execute("SELECT credits FROM groups WHERE id=?", (int(group_id),))
    row = cur.fetchone()
    balance = float(row["credits"] or 0) if row else 0.0
    cur.execute("INSERT OR IGNORE INTO credit_accounts(account,asset_type,balance,updated_at) VALUES(?,?,?,?)",
                (account, asset_type, balance, datetime.now().isoformat()))
    return account


def balance_cur(cur, account: str) -> float:
    _ensure(cur)
    cur.execute("SELECT balance FROM credit_accounts WHERE account=?", (account,))
    row = cur.fetchone()
    return float(row["balance"] or 0) if row else 0.0


def sync_user_projection_cur(cur, user_id: int) -> float:
    account = "user:" + str(int(user_id))
    balance = balance_cur(cur, account)
    cur.execute("UPDATE users SET credits=? WHERE id=?", (balance, int(user_id)))
    return balance


def sync_group_projection_cur(cur, group_id: int) -> float:
    account = "group:" + str(int(group_id))
    balance = balance_cur(cur, account)
    cur.execute("UPDATE groups SET credits=? WHERE id=?", (balance, int(group_id)))
    return balance


def reconcile_users(limit: int = 500) -> list[dict]:
    """Compare ledger user accounts with the users.credits read projection."""
    out = []
    with db_cursor() as cur:
        _ensure(cur)
        cur.execute("SELECT account,balance FROM credit_accounts WHERE account LIKE 'user:%' ORDER BY account LIMIT ?", (int(limit),))
        for row in cur.fetchall():
            try:
                uid = int(str(row["account"]).split(":", 1)[1])
            except Exception:
                continue
            cur.execute("SELECT credits FROM users WHERE id=?", (uid,))
            u = cur.fetchone()
            projected = float(u["credits"] or 0) if u else 0.0
            balance = float(row["balance"] or 0)
            if abs(balance - projected) > 1e-6:
                out.append({"account": row["account"], "ledger": balance, "projection": projected, "diff": round(balance - projected, 6)})
    return out


def reconcile_groups(limit: int = 500) -> list[dict]:
    """Compare ledger group accounts with the groups.credits read projection."""
    out = []
    with db_cursor() as cur:
        _ensure(cur)
        cur.execute("SELECT account,balance FROM credit_accounts WHERE account LIKE 'group:%' ORDER BY account LIMIT ?", (int(limit),))
        for row in cur.fetchall():
            try:
                gid = int(str(row["account"]).split(":", 1)[1])
            except Exception:
                continue
            cur.execute("SELECT credits FROM groups WHERE id=?", (gid,))
            g = cur.fetchone()
            projected = float(g["credits"] or 0) if g else 0.0
            balance = float(row["balance"] or 0)
            if abs(balance - projected) > 1e-6:
                out.append({"account": row["account"], "ledger": balance, "projection": projected, "diff": round(balance - projected, 6)})
    return out


def reconcile_all() -> dict:
    return {"users": reconcile_users(), "groups": reconcile_groups()}


def reconcile_user(user_id: int) -> dict | None:
    account = "user:" + str(int(user_id))
    with db_cursor() as cur:
        _ensure(cur)
        cur.execute("SELECT balance FROM credit_accounts WHERE account=?", (account,))
        row = cur.fetchone()
        if not row:
            return None
        cur.execute("SELECT credits FROM users WHERE id=?", (int(user_id),))
        u = cur.fetchone()
        projected = float(u["credits"] or 0) if u else 0.0
        balance = float(row["balance"] or 0)
        if abs(balance - projected) <= 1e-6:
            return None
        return {"account": account, "ledger": balance, "projection": projected, "diff": round(balance - projected, 6)}


def ledger_totals() -> dict:
    """Aggregate balances by account namespace for cross-node reconciliation."""
    totals = {}
    with db_cursor() as cur:
        _ensure(cur)
        cur.execute("SELECT account,balance FROM credit_accounts")
        for row in cur.fetchall():
            key = str(row["account"]).split(":", 1)[0] or "unknown"
            totals[key] = round(totals.get(key, 0.0) + float(row["balance"] or 0), 6)
    return {"totals": totals, "accounts": sum(1 for _ in totals)}


def backfill_hash_chain():
    """Backfill seq/prev_hash/hash for legacy rows without touching balances."""
    import hashlib as _hashlib
    with db_cursor(commit=True) as cur:
        _ensure(cur)
        cur.execute("SELECT id,transaction_id,idempotency_key,from_account,to_account,amount,seq,prev_hash,hash "
                    "FROM credit_ledger ORDER BY id")
        rows = cur.fetchall()
        prev_hash = ""
        seq = 0
        changed = 0
        for row in rows:
            if row["hash"]:
                prev_hash = row["hash"]
                seq = int(row["seq"] or seq or 0)
                continue
            seq += 1
            payload = "|".join([str(prev_hash), str(row["transaction_id"]), str(row["from_account"]),
                                str(row["to_account"]), str(row["amount"]), str(row["idempotency_key"])])
            h = _hashlib.sha256(payload.encode("utf-8")).hexdigest()
            cur.execute("UPDATE credit_ledger SET seq=?,prev_hash=?,hash=? WHERE id=?",
                        (seq, prev_hash, h, row["id"]))
            prev_hash = h
            changed += 1
        return changed


def rebuild_projections():
    """Rebuild credit_accounts balances from the append-only credit_ledger."""
    with db_cursor(commit=True) as cur:
        _ensure(cur)
        cur.execute("SELECT account FROM credit_accounts")
        accounts = [r["account"] for r in cur.fetchall()]
        cur.execute("UPDATE credit_accounts SET balance=0, updated_at=?", (datetime.now().isoformat(),))
        cur.execute("SELECT from_account,to_account,amount FROM credit_ledger ORDER BY seq,id")
        for row in cur.fetchall():
            for acct, delta in ((row["from_account"], -float(row["amount"])), (row["to_account"], float(row["amount"]))):
                cur.execute("INSERT OR IGNORE INTO credit_accounts(account,asset_type,balance,updated_at) VALUES(?,?,0,?)",
                            (acct, "credits", datetime.now().isoformat()))
                cur.execute("UPDATE credit_accounts SET balance=balance+?, updated_at=? WHERE account=?",
                            (delta, datetime.now().isoformat(), acct))
        return len(accounts)


def get_sync_cursor(peer):
    with db_cursor() as cur:
        cur.execute("SELECT last_seq FROM ledger_sync_cursors WHERE peer=?", (str(peer),))
        row = cur.fetchone()
        return int(row["last_seq"] or 0) if row else 0


def set_sync_cursor(peer, seq):
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO ledger_sync_cursors(peer,last_seq,updated_at) VALUES (?,?,CURRENT_TIMESTAMP) "
                    "ON CONFLICT(peer) DO UPDATE SET last_seq=excluded.last_seq, updated_at=CURRENT_TIMESTAMP",
                    (str(peer), int(seq)))
        return int(seq)
