"""Unified NodeAsset table built from catalog and manifests."""
from __future__ import annotations

import json
import time

from core.db import db_cursor
from core.services import node_catalog_service, node_workspace_service, node_asset_store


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
    node_catalog_service.FORCE_CATALOG = True
    try:
        catalog = node_catalog_service.list_nodes(owner_sases_id)
    finally:
        node_catalog_service.FORCE_CATALOG = False
    try:
        manifests = {m.get("node_uid"): m for m in node_workspace_service.list_manifests(owner_sases_id)}
    except Exception:
        manifests = {}
    with db_cursor(commit=True) as cur:
        cur.execute("DELETE FROM node_assets WHERE owner_sases_id=? OR (scope='official' AND owner_sases_id='')", (owner_sases_id,))
    rows = []
    for n in catalog:
        uid = n.get("node_uid")
        m = manifests.get(uid) or {}
        rows.append({"node_uid": uid, "owner_sases_id": n.get("owner_sases_id", ""), "scope": n.get("scope", ""), "title": n.get("title", ""),
                     "visibility": (m.get("visibility") or "private") if m else "private", "version": int(n.get("version") or 1),
                     "content_hash": m.get("content_hash", ""), "signature": (m.get("manifest") or {}).get("signature", ""),
                     "availability": m.get("availability", "local"), "published": bool(m), "node_type": n.get("node_type", ""),
                     "config_json": json.dumps(n.get("config") or {}, ensure_ascii=False), "locked": bool(n.get("locked")),
                     "editable": bool(n.get("editable")), "derived_from": n.get("derived_from", "")})
    for row in rows:
        node_asset_store.upsert(row)
    return len(rows)

def list_assets(owner_sases_id: str) -> list[dict]:
    if node_asset_store.count() == 0:
        rebuild_assets(owner_sases_id)
    return node_asset_store.list_for(owner_sases_id)


def get_asset(owner_sases_id: str, node_uid: str) -> dict | None:
    for a in list_assets(owner_sases_id):
        if a.get("node_uid") == node_uid:
            return a
    return None


def rebuild_all() -> int:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM node_assets")
        if int(cur.fetchone()[0]) > 0:
            return 0
        cur.execute("SELECT sases_id FROM users")
        owners = [str(r["sases_id"]) for r in cur.fetchall() if r["sases_id"]]
    rebuild_assets("")
    total = 0
    for owner in owners:
        total += rebuild_assets(owner)
    return total
