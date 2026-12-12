"""Unified NodeAsset table built from catalog and manifests."""
from __future__ import annotations

import time

from core.db import db_cursor
from core.services import node_catalog_service, node_workspace_service


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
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
                updated_at TEXT NOT NULL
            )
        """)


def rebuild_assets(owner_sases_id: str) -> int:
    ensure_schema()
    catalog = node_catalog_service.list_nodes(owner_sases_id)
    try:
        manifests = {m.get("node_uid"): m for m in node_workspace_service.list_manifests(owner_sases_id)}
    except Exception:
        manifests = {}
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    with db_cursor(commit=True) as cur:
        cur.execute("DELETE FROM node_assets WHERE owner_sases_id=? OR (scope='official' AND owner_sases_id='')", (owner_sases_id,))
        for n in catalog:
            uid = n.get("node_uid")
            m = manifests.get(uid) or {}
            cur.execute("INSERT OR REPLACE INTO node_assets(node_uid,owner_sases_id,scope,title,visibility,version,content_hash,signature,availability,published,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        (uid, n.get("owner_sases_id", ""), n.get("scope", ""), n.get("title", ""),
                         (m.get("visibility") or "private") if m else "private", int(n.get("version") or 1),
                         m.get("content_hash", ""), (m.get("manifest") or {}).get("signature", ""),
                         m.get("availability", "local"), 1 if m else 0, now))
    return len(catalog)


def list_assets(owner_sases_id: str) -> list[dict]:
    rebuild_assets(owner_sases_id)
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_assets WHERE owner_sases_id=? OR scope='official' ORDER BY scope DESC, node_uid", (owner_sases_id,))
        out = []
        for r in cur.fetchall():
            d = dict(r); d["published"] = bool(d.get("published")); out.append(d)
        return out


def get_asset(owner_sases_id: str, node_uid: str) -> dict | None:
    for a in list_assets(owner_sases_id):
        if a.get("node_uid") == node_uid:
            return a
    return None
