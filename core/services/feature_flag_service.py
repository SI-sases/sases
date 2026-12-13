"""Feature flags for gated client capabilities."""
from __future__ import annotations

import time
from core.db import db_cursor

DEFAULTS = {"node_editor": False, "merchant_nodes": False, "marketplace": False, "credit_redeem": False}


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("CREATE TABLE IF NOT EXISTS feature_flags(name TEXT PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL)")
        for name, enabled in DEFAULTS.items():
            cur.execute("INSERT OR IGNORE INTO feature_flags(name,enabled,updated_at) VALUES(?,?,?)", (name, 1 if enabled else 0, time.strftime("%Y-%m-%dT%H:%M:%S")))


def all_flags() -> dict:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT name,enabled FROM feature_flags")
        return {str(r["name"]): bool(r["enabled"]) for r in cur.fetchall()}


def set_flag(name: str, enabled: bool) -> dict:
    if name not in DEFAULTS:
        raise ValueError("unknown flag")
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO feature_flags(name,enabled,updated_at) VALUES(?,?,?) ON CONFLICT(name) DO UPDATE SET enabled=excluded.enabled,updated_at=excluded.updated_at",
                    (name, 1 if enabled else 0, time.strftime("%Y-%m-%dT%H:%M:%S")))
    return all_flags()


def cdk_enforced() -> bool:
    import os
    return os.environ.get("SASES_CDK_ENFORCE", "0").lower() in ("1", "true", "yes")
