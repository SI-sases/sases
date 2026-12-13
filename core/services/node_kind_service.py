"""Node kind policy registry (foundation for merchant/game/mini)."""
from __future__ import annotations

import time
from core.db import db_cursor

DEFAULTS = {
    "official": {"namespace": "si", "requires_stake": False, "requires_review": False},
    "user": {"namespace": "u", "requires_stake": False, "requires_review": False},
    "merchant": {"namespace": "merchant", "requires_stake": True, "requires_review": True},
    "game": {"namespace": "game", "requires_stake": True, "requires_review": True},
    "mini": {"namespace": "mini", "requires_stake": True, "requires_review": True},
}


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS node_kinds(
            name TEXT PRIMARY KEY, namespace TEXT NOT NULL, requires_stake INTEGER NOT NULL DEFAULT 0,
            requires_review INTEGER NOT NULL DEFAULT 0, enabled INTEGER NOT NULL DEFAULT 1, updated_at TEXT NOT NULL)""")
        for name, d in DEFAULTS.items():
            cur.execute("INSERT OR IGNORE INTO node_kinds(name,namespace,requires_stake,requires_review,enabled,updated_at) VALUES(?,?,?,?,?,?)",
                        (name, d["namespace"], 1 if d["requires_stake"] else 0, 1 if d["requires_review"] else 0, 1, time.strftime("%Y-%m-%dT%H:%M:%S")))


def list_kinds() -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_kinds ORDER BY name")
        out = []
        for r in cur.fetchall():
            d = dict(r); d["requires_stake"] = bool(d["requires_stake"]); d["requires_review"] = bool(d["requires_review"]); d["enabled"] = bool(d["enabled"]); out.append(d)
        return out


def set_policy(name: str, enabled: bool | None = None, requires_stake: bool | None = None) -> dict:
    ensure_schema()
    if name not in DEFAULTS:
        raise ValueError("unknown kind")
    with db_cursor(commit=True) as cur:
        if enabled is not None:
            cur.execute("UPDATE node_kinds SET enabled=?,updated_at=? WHERE name=?", (1 if enabled else 0, time.strftime("%Y-%m-%dT%H:%M:%S"), name))
        if requires_stake is not None:
            cur.execute("UPDATE node_kinds SET requires_stake=?,updated_at=? WHERE name=?", (1 if requires_stake else 0, time.strftime("%Y-%m-%dT%H:%M:%S"), name))
    for k in list_kinds():
        if k["name"] == name:
            return k
    return {}
