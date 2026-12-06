import uuid
# core/services/credit_service.py
from ..db import db_cursor
from datetime import datetime


def _ledger():
    from . import credit_ledger_service as mod
    return mod

def get_balance(user_id: int):
    with db_cursor() as cur:
        cur.execute("SELECT credits FROM users WHERE id=?", (user_id,))
        user = cur.fetchone()
    if not user:
        return None
    return user["credits"] or 0


def get_history(user_id: int, limit: int = 50):
    with db_cursor() as cur:
        cur.execute("""
            SELECT id, action, event_type, points, model_source, detail, created_at
            FROM contribution_log
            WHERE user_id=?
            ORDER BY id DESC
            LIMIT ?
        """, (user_id, limit))
        rows = cur.fetchall()
    return [dict(row) for row in rows]


def add_credit(user_id: int, amount: float, action: str = "手动调整", detail: str = "", event_type: str = "manual"):
    """增加积分（或负数扣减），并写入日志"""
    amount = float(amount)
    with db_cursor(commit=True) as cur:
        _ledger().ensure_user_account_cur(cur, user_id)
        if amount > 0:
            _ledger().post_transfer_cur(cur, "mint:credits", "user:" + str(user_id), amount,
                                      "manual", "", "manual:" + str(user_id) + ":" + uuid.uuid4().hex)
        elif amount < 0:
            _ledger().post_transfer_cur(cur, "user:" + str(user_id), "mint:credits", abs(amount),
                                      "manual", "", "manual:" + str(user_id) + ":" + uuid.uuid4().hex)
        _ledger().sync_user_projection_cur(cur, user_id)
        cur.execute("""
            INSERT INTO contribution_log (user_id, action, event_type, points, detail, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (user_id, action, event_type, amount, detail, datetime.now().isoformat()))
    return True


def get_today_passive_points(user_id: int) -> int:
    """获取用户今日被动授粉积分"""
    today_start = datetime.combine(datetime.today(), datetime.min.time()).isoformat()
    with db_cursor() as cur:
        cur.execute("""
            SELECT COALESCE(SUM(points), 0) as total FROM contribution_log
            WHERE user_id=? AND event_type='passive_pollination' AND created_at >= ?
        """, (user_id, today_start))
        row = cur.fetchone()
        return row["total"] if row else 0


def _ensure_pool_table():
    with db_cursor(commit=True) as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS credit_pool (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            amount REAL NOT NULL,
            source TEXT,
            created_at TEXT
        )""")


def get_pool_balance():
    _ensure_pool_table()
    with db_cursor() as cur:
        cur.execute("SELECT COALESCE(SUM(amount), 0) FROM credit_pool")
        return cur.fetchone()[0]


def _add_to_pool(amount, source):
    _ensure_pool_table()
    with db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO credit_pool (amount, source, created_at) VALUES (?, ?, ?)",
            (amount, source, datetime.now().isoformat())
        )


def get_pool_history(limit: int = 50):
    _ensure_pool_table()
    with db_cursor() as cur:
        cur.execute("SELECT id, amount, source, created_at FROM credit_pool ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(r) for r in cur.fetchall()]


def deduct_credits(user_id: int, amount: float, reason: str = "", detail: str = ""):
    """扣减积分；50% 进入平台积分池，50% 销毁（v0.20）。"""
    amt = abs(float(amount))
    if amt <= 0:
        return True
    pool_part = round(amt * 0.5, 6)
    burn_part = round(amt - pool_part, 6)
    with db_cursor(commit=True) as cur:
        _ledger().ensure_user_account_cur(cur, user_id)
        stamp = datetime.now().isoformat()
        if pool_part > 0:
            _ledger().post_transfer_cur(cur, "user:" + str(user_id), "platform:pool", pool_part,
                                      "deduct", "", "deduct:" + str(user_id) + ":" + uuid.uuid4().hex + ":pool")
        if burn_part > 0:
            _ledger().post_transfer_cur(cur, "user:" + str(user_id), "platform:burn", burn_part,
                                      "deduct", "", "deduct:" + str(user_id) + ":" + uuid.uuid4().hex + ":burn")
        _ledger().sync_user_projection_cur(cur, user_id)
        cur.execute("""
            INSERT INTO contribution_log (user_id, action, event_type, points, detail, created_at)
            VALUES (?, ?, 'deduct', ?, ?, ?)
        """, (user_id, reason or "扣减", -amt, detail, stamp))
        if pool_part > 0:
            cur.execute("INSERT INTO credit_pool (amount, source, created_at) VALUES (?, ?, ?)",
                        (pool_part, reason or "deduct", stamp))
    return True


def transfer_local(sender_id: int, target_id: int, amount: float) -> dict:
    """Transfer credits between two users on this node through the ledger."""
    amount = float(amount)
    if amount <= 0:
        raise ValueError("amount must be positive")
    if int(sender_id) == int(target_id):
        raise ValueError("cannot transfer to yourself")
    with db_cursor(commit=True) as cur:
        _ledger().ensure_user_account_cur(cur, sender_id)
        _ledger().ensure_user_account_cur(cur, target_id)
        key = "transfer:" + str(sender_id) + ":" + str(target_id) + ":" + datetime.now().isoformat()
        result = _ledger().post_transfer_cur(cur, "user:" + str(sender_id), "user:" + str(target_id),
                                           amount, "transfer", str(target_id), key)
        _ledger().sync_user_projection_cur(cur, sender_id)
        _ledger().sync_user_projection_cur(cur, target_id)
        cur.execute("""INSERT INTO contribution_log (user_id, action, event_type, points, detail, created_at)
                       VALUES (?, '转账支出', 'transfer', ?, ?, ?)""",
                    (sender_id, -amount, "to user:" + str(target_id), datetime.now().isoformat()))
        cur.execute("""INSERT INTO contribution_log (user_id, action, event_type, points, detail, created_at)
                       VALUES (?, '转账收入', 'transfer', ?, ?, ?)""",
                    (target_id, amount, "from user:" + str(sender_id), datetime.now().isoformat()))
    return result
