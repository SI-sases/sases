"""Persist Hive alerts received from webhook/self-monitoring."""
from __future__ import annotations
import json
from datetime import datetime
from ..db import db_cursor


def _ensure(cur):
    cur.execute("""CREATE TABLE IF NOT EXISTS hive_alerts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source TEXT NOT NULL DEFAULT '',
        payload_json TEXT NOT NULL,
        created_at TEXT NOT NULL)""")


def record(source: str, payload) -> dict:
    now = datetime.now().isoformat()
    with db_cursor(commit=True) as cur:
        _ensure(cur)
        cur.execute("INSERT INTO hive_alerts(source,payload_json,created_at) VALUES(?,?,?)",
                    (str(source or ""), json.dumps(payload, ensure_ascii=False), now))
        return {"ok": True, "id": cur.lastrowid}


def list_alerts(limit: int = 100) -> list[dict]:
    with db_cursor() as cur:
        _ensure(cur)
        cur.execute("SELECT * FROM hive_alerts ORDER BY id DESC LIMIT ?", (min(max(1, int(limit)), 500),))
        return [dict(r) for r in cur.fetchall()]
