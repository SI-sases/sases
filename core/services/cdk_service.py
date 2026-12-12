"""CDK codes that unlock per-user feature flags."""
from __future__ import annotations

import secrets
import time
from core.db import db_cursor
from core.services import feature_flag_service


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS cdk_codes(
            code TEXT PRIMARY KEY, feature TEXT NOT NULL, max_uses INTEGER NOT NULL DEFAULT 1,
            used_count INTEGER NOT NULL DEFAULT 0, expires_at TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS user_features(
            user_id INTEGER NOT NULL, name TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
            expires_at TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL, PRIMARY KEY(user_id,name))""")


def create_code(feature: str, max_uses: int = 1, days: int = 30) -> dict:
    ensure_schema()
    if feature not in feature_flag_service.DEFAULTS:
        raise ValueError("unknown feature")
    code = "SASES-" + secrets.token_hex(4).upper()
    from datetime import datetime, timedelta
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    expires = (datetime.now() + timedelta(days=max(1, int(days)))).isoformat()
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO cdk_codes(code,feature,max_uses,used_count,expires_at,status,created_at) VALUES(?,?,?,?,?,?,?)",
                    (code, feature, int(max_uses), 0, expires, "active", now))
    return {"code": code, "feature": feature, "max_uses": int(max_uses), "expires_at": expires}


def redeem(user_id: int, code: str) -> dict:
    ensure_schema()
    code = (code or "").strip().upper()
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT * FROM cdk_codes WHERE code=?", (code,))
        r = cur.fetchone()
        if not r:
            raise ValueError("invalid code")
        row = dict(r)
        if row["status"] != "active" or int(row["used_count"]) >= int(row["max_uses"]):
            raise ValueError("code exhausted")
        if row["expires_at"] and row["expires_at"] < time.strftime("%Y-%m-%dT%H:%M:%S"):
            raise ValueError("code expired")
        cur.execute("UPDATE cdk_codes SET used_count=used_count+1 WHERE code=?", (code,))
        cur.execute("INSERT INTO user_features(user_id,name,enabled,expires_at,updated_at) VALUES(?,?,?,?,?) ON CONFLICT(user_id,name) DO UPDATE SET enabled=1,expires_at=excluded.expires_at,updated_at=excluded.updated_at",
                    (int(user_id), row["feature"], 1, row["expires_at"], time.strftime("%Y-%m-%dT%H:%M:%S")))
    return {"ok": True, "feature": row["feature"]}


def user_flags(user_id: int) -> dict:
    ensure_schema()
    out = {}
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    with db_cursor() as cur:
        cur.execute("SELECT name,enabled,expires_at FROM user_features WHERE user_id=?", (int(user_id),))
        for r in cur.fetchall():
            if r["expires_at"] and r["expires_at"] < now:
                continue
            out[str(r["name"])] = bool(r["enabled"])
    return out
