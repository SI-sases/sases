"""Same-account cross-device transfer channel (WeChat File Transfer style)."""
from __future__ import annotations

from ..master_config import master_url
import json
from datetime import datetime
from ..db import db_cursor


def ensure_schema():
    with db_cursor(commit=True) as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS device_transfer_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                content TEXT NOT NULL DEFAULT '',
                attachments TEXT,
                created_at TEXT NOT NULL
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_device_transfer_user ON device_transfer_messages(user_id,id)")


def add_message(user_id: int, content: str, attachments=None) -> dict:
    ensure_schema()
    att = json.dumps(attachments, ensure_ascii=False) if attachments else None
    now = datetime.now().isoformat()
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO device_transfer_messages(user_id,content,attachments,created_at) VALUES(?,?,?,?)",
                    (int(user_id), str(content or ""), att, now))
        mid = cur.lastrowid
    return {"id": mid, "sender": "me", "content": content or "", "attachments": att, "created_at": now}


def list_messages(user_id: int, after_id: int = 0, limit: int = 100) -> list[dict]:
    ensure_schema()
    limit = max(1, min(int(limit or 100), 200))
    with db_cursor() as cur:
        cur.execute("SELECT id,content,attachments,created_at FROM device_transfer_messages "
                    "WHERE user_id=? AND id>? ORDER BY id ASC LIMIT ?", (int(user_id), int(after_id or 0), limit))
        rows = [dict(r) for r in cur.fetchall()]
    for r in rows:
        r["sender"] = "me"
    return rows
