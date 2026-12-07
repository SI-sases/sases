"""Unified feedback inbox for chat/main-AGI projection."""
from __future__ import annotations

import time
from core.db import db_cursor


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS feedback_inbox (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER,
                source TEXT NOT NULL,
                severity TEXT NOT NULL DEFAULT 'P2',
                title TEXT NOT NULL,
                body TEXT,
                status TEXT NOT NULL DEFAULT 'unread',
                dedupe_key TEXT UNIQUE,
                created_at TEXT NOT NULL,
                delivered_at TEXT,
                resolved_at TEXT
            )
            """
        )


def add(conversation_id=None, source="agent", severity="P2", title="", body="",
        dedupe_key="") -> int:
    ensure_schema()
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    with db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT OR IGNORE INTO feedback_inbox"
            "(conversation_id,source,severity,title,body,status,dedupe_key,created_at) "
            "VALUES (?,?,?,?,?,'unread',?,?)",
            (int(conversation_id) if conversation_id else None, str(source or "agent"),
             str(severity or "P2"), str(title or "反馈")[:300], str(body or "")[:4000],
             str(dedupe_key or ""), now),
        )
        return int(cur.lastrowid or 0)


def pending(conversation_id=None, limit=20) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        if conversation_id:
            cur.execute(
                "SELECT * FROM feedback_inbox WHERE conversation_id=? AND status='unread' "
                "ORDER BY id LIMIT ?", (int(conversation_id), int(limit)))
        else:
            cur.execute(
                "SELECT * FROM feedback_inbox WHERE status='unread' ORDER BY id LIMIT ?",
                (int(limit),))
        return [dict(r) for r in cur.fetchall()]


def mark_delivered(ids) -> int:
    if not ids:
        return 0
    ensure_schema()
    marks = ",".join("?" for _ in ids)
    with db_cursor(commit=True) as cur:
        cur.execute(
            f"UPDATE feedback_inbox SET status='delivered', delivered_at=CURRENT_TIMESTAMP "
            f"WHERE status='unread' AND id IN ({marks})", [int(i) for i in ids])
        return int(cur.rowcount)


def resolve(feedback_id) -> bool:
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute(
            "UPDATE feedback_inbox SET status='resolved', resolved_at=CURRENT_TIMESTAMP "
            "WHERE id=?", (int(feedback_id),))
        return cur.rowcount > 0

def recent(limit=20) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute(
            "SELECT * FROM feedback_inbox WHERE status<>'resolved' ORDER BY id DESC LIMIT ?",
            (int(limit),))
        return [dict(r) for r in cur.fetchall()]
