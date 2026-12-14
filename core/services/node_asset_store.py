"""Low-level node_assets table access (no catalog imports)."""
from __future__ import annotations

import time

from core.db import db_cursor


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        for col, ddl in (("node_type", "TEXT NOT NULL DEFAULT ''"), ("config_json", "TEXT NOT NULL DEFAULT '{}'"), ("locked", "INTEGER NOT NULL DEFAULT 0"), ("editable", "INTEGER NOT NULL DEFAULT 1"), ("derived_from", "TEXT NOT NULL DEFAULT ''")):
            try:
                cur.execute(f"ALTER TABLE node_assets ADD COLUMN {col} {ddl}")
            except Exception:
                pass
        cur.execute("""
            CREATE TABLE IF NOT EXISTS node_assets (
                node_uid TEXT PRIMARY KEY,
                owner_sases_id TEXT NOT NULL DEFAULT '',
                scope TEXT NOT NULL DEFAULT '',
                title TEXT NOT NULL DEFAULT '',
                visibility TEXT NOT NULL DEFAULT 'private',
                version INTEGER NOT NULL DEFAULT 1,
                content_hash TEXT NOT NULL DEFAULT '',
                signature TEXT NOT NULL DEFAULT '',
                availability TEXT NOT NULL DEFAULT 'local',
                published INTEGER NOT NULL DEFAULT 0,
                node_type TEXT NOT NULL DEFAULT '',
                config_json TEXT NOT NULL DEFAULT '{}',
                locked INTEGER NOT NULL DEFAULT 0,
                editable INTEGER NOT NULL DEFAULT 1,
                derived_from TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            )
        """)


def upsert(row: dict) -> None:
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT OR REPLACE INTO node_assets(node_uid,owner_sases_id,scope,title,visibility,version,content_hash,signature,availability,published,node_type,config_json,locked,editable,derived_from,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (row.get("node_uid"), row.get("owner_sases_id", ""), row.get("scope", ""), row.get("title", ""),
                     row.get("visibility", "private"), int(row.get("version") or 1), row.get("content_hash", ""),
                     row.get("signature", ""), row.get("availability", "local"), 1 if row.get("published") else 0,
                     row.get("node_type", ""), row.get("config_json", "{}"), 1 if row.get("locked") else 0,
                     1 if row.get("editable", True) else 0, row.get("derived_from", ""), time.strftime("%Y-%m-%dT%H:%M:%S")))


def delete(node_uid: str) -> None:
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute("DELETE FROM node_assets WHERE node_uid=?", (node_uid,))


def list_for(owner_sases_id: str) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_assets WHERE owner_sases_id=? OR scope='official' ORDER BY scope DESC, node_uid", (owner_sases_id,))
        out = []
        for r in cur.fetchall():
            d = dict(r); d["published"] = bool(d.get("published")); out.append(d)
        return out


def count() -> int:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM node_assets")
        return int(cur.fetchone()[0] or 0)


def approve(node_uid: str) -> None:
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE node_assets SET published=1,updated_at=? WHERE node_uid=?", (time.strftime("%Y-%m-%dT%H:%M:%S"), node_uid))


def unpublish(node_uid: str) -> None:
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE node_assets SET published=0,updated_at=? WHERE node_uid=?", (time.strftime("%Y-%m-%dT%H:%M:%S"), node_uid))


def get(node_uid: str) -> dict | None:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_assets WHERE node_uid=?", (node_uid,))
        r = cur.fetchone()
        if not r:
            return None
        d = dict(r); d["published"] = bool(d.get("published")); return d


def list_published() -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_assets WHERE published=1 AND visibility='public' ORDER BY updated_at DESC")
        out = []
        for r in cur.fetchall():
            d = dict(r); d["published"] = bool(d.get("published")); out.append(d)
        return out
