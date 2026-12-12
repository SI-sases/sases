"""Credit transfer risk checks: velocity, new-account limits, cycles."""
from __future__ import annotations

import time
from datetime import datetime, timedelta

from core.db import db_cursor


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS credit_transfer_edges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender_id INTEGER NOT NULL,
                target_id INTEGER NOT NULL,
                amount REAL NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS credit_risk_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                kind TEXT NOT NULL,
                detail TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
        """)


def _account_age_days(user_id: int) -> float:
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


def _daily_sent(user_id: int) -> float:
    since = (datetime.now() - timedelta(days=1)).isoformat()
    with db_cursor() as cur:
        cur.execute("SELECT COALESCE(SUM(amount),0) FROM credit_transfer_edges WHERE sender_id=? AND created_at>=?", (int(user_id), since))
        return float(cur.fetchone()[0] or 0)


def _has_cycle(sender_id: int, target_id: int, max_depth: int = 6) -> bool:
    since = (datetime.now() - timedelta(hours=24)).isoformat()
    with db_cursor() as cur:
        cur.execute("SELECT sender_id,target_id FROM credit_transfer_edges WHERE created_at>=?", (since,))
        edges = [(int(a), int(b)) for a, b in cur.fetchall()]
    # Would adding sender->target create a path target -> ... -> sender?
    graph: dict[int, list[int]] = {}
    for a, b in edges:
        graph.setdefault(a, []).append(b)
    stack = [(int(target_id), 0)]
    seen = set()
    while stack:
        node, depth = stack.pop()
        if node == int(sender_id):
            return True
        if depth >= max_depth or node in seen:
            continue
        seen.add(node)
        for nxt in graph.get(node, []):
            stack.append((nxt, depth + 1))
    return False


def check_transfer(sender_id: int, target_id: int, amount: float) -> None:
    ensure_schema()
    amount = float(amount)
    if amount <= 0:
        raise ValueError("amount must be positive")
    if int(sender_id) == int(target_id):
        raise ValueError("cannot transfer to yourself")
    if _has_cycle(sender_id, target_id):
        raise ValueError("circular transfer detected")
    age = _account_age_days(sender_id)
    limit = None
    if age < 7:
        limit = 20.0
    elif age < 30:
        limit = 100.0
    if limit is not None and _daily_sent(sender_id) + amount > limit:
        raise ValueError("daily transfer limit exceeded for new account")


def record_transfer(sender_id: int, target_id: int, amount: float) -> None:
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO credit_transfer_edges(sender_id,target_id,amount,created_at) VALUES(?,?,?,?)",
                    (int(sender_id), int(target_id), float(amount), datetime.now().isoformat()))


def record_event(user_id: int, kind: str, detail: str = "") -> None:
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO credit_risk_events(user_id,kind,detail,created_at) VALUES(?,?,?,?)",
                    (int(user_id), str(kind)[:50], str(detail)[:300], datetime.now().isoformat()))


def risk(user_id: int) -> dict:
    ensure_schema()
    since = (datetime.now() - timedelta(days=30)).isoformat()
    with db_cursor() as cur:
        cur.execute("SELECT kind, COUNT(*) AS n FROM credit_risk_events WHERE user_id=? AND created_at>=? GROUP BY kind", (int(user_id), since))
        rows = cur.fetchall()
        cur.execute("SELECT COUNT(*) FROM credit_risk_events WHERE user_id=? AND created_at>=?", (int(user_id), since))
        total = int(cur.fetchone()[0] or 0)
    weights = {"self_transfer": 30, "circular_transfer": 50, "daily_limit": 20}
    score = min(100, sum(weights.get(str(r["kind"]), 5) * int(r["n"]) for r in rows))
    level = "high" if score >= 60 else ("medium" if score >= 25 else "low")
    return {"user_id": int(user_id), "score": score, "level": level, "events": total, "by_kind": {str(r["kind"]): int(r["n"]) for r in rows}}
