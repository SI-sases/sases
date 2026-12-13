"""Node market listings (foundation, no checkout yet)."""
from __future__ import annotations

import secrets
import time
from core.db import db_cursor


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS node_listings(
            id INTEGER PRIMARY KEY AUTOINCREMENT, listing_id TEXT UNIQUE NOT NULL,
            node_uid TEXT NOT NULL, seller_sases_id TEXT NOT NULL, price REAL NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL)""")


def create(seller: str, node_uid: str, price: float = 0) -> dict:
    ensure_schema()
    price = float(price)
    if price < 0:
        raise ValueError("invalid price")
    from core.services import node_asset_store
    owned = [a for a in node_asset_store.list_for(seller) if a.get("node_uid") == node_uid]
    if not owned:
        raise ValueError("node not found")
    if not owned[0].get("published"):
        raise ValueError("node must be published")
    lid = "lst_" + secrets.token_hex(8)
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO node_listings(listing_id,node_uid,seller_sases_id,price,status,created_at) VALUES(?,?,?,?,?,?)",
                    (lid, node_uid, seller, price, "active", time.strftime("%Y-%m-%dT%H:%M:%S")))
    return get(lid) or {}


def get(listing_id: str) -> dict | None:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_listings WHERE listing_id=?", (listing_id,))
        r = cur.fetchone()
        return dict(r) if r else None


def list_active(limit: int = 100) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_listings WHERE status='active' ORDER BY id DESC LIMIT ?", (int(limit),))
        return [dict(r) for r in cur.fetchall()]


def close(seller: str, listing_id: str) -> dict:
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE node_listings SET status='closed' WHERE listing_id=? AND seller_sases_id=?", (listing_id, seller))
        if cur.rowcount == 0:
            raise KeyError("listing not found")
    return get(listing_id) or {}
