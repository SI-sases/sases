"""Lightweight steering queue for an in-flight conversation."""
from __future__ import annotations

import time

from core.db import db_cursor


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS interaction_steering (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )


def set_steer(conversation_id: int, content: str) -> dict:
    ensure_schema()
    text = str(content or "").strip()
    if not conversation_id or not text:
        raise ValueError("conversation_id and content are required")
    with db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO interaction_steering(conversation_id,content,created_at) VALUES (?,?,?)",
            (int(conversation_id), text, time.strftime("%Y-%m-%dT%H:%M:%S")),
        )
    return {"ok": True}


def pop_steer(conversation_id: int) -> str:
    ensure_schema()
    if not conversation_id:
        return ""
    with db_cursor(commit=True) as cur:
        cur.execute(
            "SELECT id,content FROM interaction_steering WHERE conversation_id=? ORDER BY id LIMIT 1",
            (int(conversation_id),),
        )
        row = cur.fetchone()
        if not row:
            return ""
        cur.execute("DELETE FROM interaction_steering WHERE id=?", (row[0],))
    return str(row[1] or "")
