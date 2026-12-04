"""Web Push subscription storage (delivery is added when VAPID is configured)."""
from __future__ import annotations
import time, uuid
from core.db import db_cursor

def ensure_schema():
    with db_cursor(commit=True) as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS push_subscriptions (
            id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, endpoint TEXT NOT NULL UNIQUE,
            p256dh TEXT, auth TEXT, created_at TEXT NOT NULL)""")

def subscribe(user_id: int, endpoint: str, p256dh: str = "", auth: str = "") -> dict:
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT id FROM push_subscriptions WHERE endpoint=?", (endpoint,))
        row = cur.fetchone()
        if row:
            cur.execute("UPDATE push_subscriptions SET user_id=?, p256dh=?, auth=? WHERE id=?",
                        (int(user_id), p256dh, auth, row["id"]))
            return {"id": row["id"], "updated": True}
        sid = "push_" + uuid.uuid4().hex[:16]
        cur.execute("INSERT INTO push_subscriptions(id,user_id,endpoint,p256dh,auth,created_at) VALUES (?,?,?,?,?,?)",
                    (sid, int(user_id), endpoint, p256dh, auth, time.strftime("%Y-%m-%dT%H:%M:%S")))
        return {"id": sid, "updated": False}

def unsubscribe(user_id: int, endpoint: str) -> bool:
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute("DELETE FROM push_subscriptions WHERE user_id=? AND endpoint=?", (int(user_id), endpoint))
        return cur.rowcount > 0

def list_for_user(user_id: int) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT id,endpoint,p256dh,auth,created_at FROM push_subscriptions WHERE user_id=? ORDER BY created_at DESC", (int(user_id),))
        return [dict(r) for r in cur.fetchall()]
