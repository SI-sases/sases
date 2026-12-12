"""Tool server registry: capability, trust, stake, signed results."""
from __future__ import annotations

import json
import secrets
import time

from core.db import db_cursor

LEVELS = {"trusted", "verified", "probation", "untrusted"}


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS tool_servers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                server_id TEXT UNIQUE NOT NULL,
                owner_sases_id TEXT NOT NULL DEFAULT '',
                name TEXT NOT NULL DEFAULT '',
                public_key TEXT NOT NULL DEFAULT '',
                endpoint TEXT NOT NULL DEFAULT '',
                capabilities TEXT NOT NULL DEFAULT '[]',
                stake REAL NOT NULL DEFAULT 0,
                trust_level TEXT NOT NULL DEFAULT 'probation',
                status TEXT NOT NULL DEFAULT 'active',
                score REAL NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                last_seen TEXT NOT NULL DEFAULT ''
            )
        """)


def _row(r) -> dict:
    d = dict(r)
    try: d["capabilities"] = json.loads(d.get("capabilities") or "[]")
    except Exception: d["capabilities"] = []
    return d


def register(owner_sases_id: str, name: str, public_key: str = "", endpoint: str = "", capabilities: list | None = None, stake: float = 0) -> dict:
    ensure_schema()
    if not name.strip():
        raise ValueError("name required")
    sid = "ts_" + secrets.token_hex(8)
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO tool_servers(server_id,owner_sases_id,name,public_key,endpoint,capabilities,stake,trust_level,status,created_at,last_seen) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (sid, owner_sases_id, name.strip(), public_key, endpoint, json.dumps(capabilities or [], ensure_ascii=False), float(stake), "probation", "active", now, now))
    return get(sid) or {}


def get(server_id: str) -> dict | None:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM tool_servers WHERE server_id=?", (server_id,))
        r = cur.fetchone()
        return _row(r) if r else None


def list_servers(capability: str = "") -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM tool_servers WHERE status='active' ORDER BY score DESC, created_at DESC")
        items = [_row(r) for r in cur.fetchall()]
    if capability:
        items = [x for x in items if capability in (x.get("capabilities") or [])]
    return items


def set_trust(server_id: str, trust_level: str, stake: float | None = None) -> dict:
    if trust_level not in LEVELS:
        raise ValueError("invalid trust_level")
    if not get(server_id):
        raise KeyError("server not found")
    with db_cursor(commit=True) as cur:
        if stake is None:
            cur.execute("UPDATE tool_servers SET trust_level=? WHERE server_id=?", (trust_level, server_id))
        else:
            cur.execute("UPDATE tool_servers SET trust_level=?,stake=? WHERE server_id=?", (trust_level, float(stake), server_id))
    return get(server_id) or {}


def verify_result(public_key: str, signature: str, payload: dict) -> bool:
    from core.node import identity
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return identity.verify(public_key, signature, raw)
