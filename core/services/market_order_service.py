"""Node market orders with credit escrow and entitlement."""
from __future__ import annotations

import secrets
import time
from core.db import db_cursor
from core.services import credit_ledger_service as ledger


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS node_market_orders(
            id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT UNIQUE NOT NULL,
            listing_id TEXT NOT NULL, node_uid TEXT NOT NULL, buyer_sases_id TEXT NOT NULL,
            seller_sases_id TEXT NOT NULL, price REAL NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'pending', fee REAL NOT NULL DEFAULT 0, created_at TEXT NOT NULL, finished_at TEXT NOT NULL DEFAULT '')""")
        try:
            cur.execute("ALTER TABLE node_market_orders ADD COLUMN fee REAL NOT NULL DEFAULT 0")
        except Exception:
            pass
        cur.execute("""CREATE TABLE IF NOT EXISTS node_entitlements(
            id INTEGER PRIMARY KEY AUTOINCREMENT, buyer_sases_id TEXT NOT NULL,
            node_uid TEXT NOT NULL, order_id TEXT NOT NULL, created_at TEXT NOT NULL,
            UNIQUE(buyer_sases_id,node_uid))""")


def _listing(listing_id: str) -> dict | None:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_listings WHERE listing_id=?", (listing_id,))
        r = cur.fetchone()
        return dict(r) if r else None


def create_order(buyer: str, listing_id: str) -> dict:
    ensure_schema()
    l = _listing(listing_id)
    if not l or l.get("status") != "active":
        raise ValueError("listing not active")
    if l["seller_sases_id"] == buyer:
        raise ValueError("cannot buy your own node")
    oid = "ord_" + secrets.token_hex(8)
    price = float(l["price"] or 0)
    if price > 0:
        with db_cursor(commit=True) as cur:
            cur.execute("SELECT id FROM users WHERE sases_id=?", (buyer,))
            u = cur.fetchone()
            if not u:
                raise ValueError("buyer not found")
            ledger.ensure_user_account_cur(cur, int(u["id"]))
            ledger.hold_cur(cur, "user:" + str(int(u["id"])), "market:" + oid, price, "market_order", oid, "market_hold:" + oid)
            ledger.sync_user_projection_cur(cur, int(u["id"]))
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO node_market_orders(order_id,listing_id,node_uid,buyer_sases_id,seller_sases_id,price,status,created_at) VALUES(?,?,?,?,?,?,?,?)",
                    (oid, listing_id, l["node_uid"], buyer, l["seller_sases_id"], price, "pending", time.strftime("%Y-%m-%dT%H:%M:%S")))
        cur.execute("UPDATE node_listings SET status='reserved' WHERE listing_id=?", (listing_id,))
    return get(buyer, oid) or {}


def get(buyer: str, order_id: str) -> dict | None:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_market_orders WHERE order_id=? AND buyer_sases_id=?", (order_id, buyer))
        r = cur.fetchone()
        return dict(r) if r else None


def confirm(buyer: str, order_id: str) -> dict:
    order = get(buyer, order_id)
    if not order or order["status"] != "pending":
        raise ValueError("order not pending")
    with db_cursor(commit=True) as cur:
        price = float(order["price"])
        fee = 0.0
        if price > 0:
            import os
            bps = max(0, min(2000, int(os.environ.get("SASES_MARKET_FEE_BPS", "500") or 500)))
            fee = round(price * bps / 10000.0, 6)
            net = round(price - fee, 6)
            if net > 0:
                ledger.settle_cur(cur, "market:" + order_id, "user:" + str(_uid_cur(cur, order["seller_sases_id"])), net, "market_order", order_id, "market_settle:" + order_id)
            if fee > 0:
                ledger.settle_cur(cur, "market:" + order_id, "platform:pool", fee, "market_fee", order_id, "market_fee:" + order_id)
        cur.execute("INSERT OR IGNORE INTO node_entitlements(buyer_sases_id,node_uid,order_id,created_at) VALUES(?,?,?,?)", (buyer, order["node_uid"], order_id, time.strftime("%Y-%m-%dT%H:%M:%S")))
        cur.execute("UPDATE node_market_orders SET status='completed',fee=?,finished_at=? WHERE order_id=?", (fee, time.strftime("%Y-%m-%dT%H:%M:%S"), order_id))
        cur.execute("UPDATE node_listings SET status='sold' WHERE listing_id=?", (order["listing_id"],))
    return get(buyer, order_id) or {}


def refund(buyer: str, order_id: str) -> dict:
    order = get(buyer, order_id)
    if not order or order["status"] != "pending":
        raise ValueError("order not pending")
    with db_cursor(commit=True) as cur:
        if float(order["price"]) > 0:
            ledger.refund_cur(cur, "market:" + order_id, "user:" + str(_uid_cur(cur, buyer)), float(order["price"]), "market_order", order_id, "market_refund:" + order_id)
        cur.execute("UPDATE node_market_orders SET status='refunded',finished_at=? WHERE order_id=?", (time.strftime("%Y-%m-%dT%H:%M:%S"), order_id))
        cur.execute("UPDATE node_listings SET status='active' WHERE listing_id=?", (order["listing_id"],))
    return get(buyer, order_id) or {}


def _uid_cur(cur, sases_id: str) -> int:
    cur.execute("SELECT id FROM users WHERE sases_id=?", (sases_id,))
    r = cur.fetchone()
    if not r:
        raise ValueError("user not found")
    return int(r["id"])


def entitlements(buyer: str) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_entitlements WHERE buyer_sases_id=?", (buyer,))
        return [dict(r) for r in cur.fetchall()]


def has_entitlement(buyer: str, node_uid: str) -> bool:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT 1 FROM node_entitlements WHERE buyer_sases_id=? AND node_uid=?", (buyer, node_uid))
        return bool(cur.fetchone())


def is_paid_node(node_uid: str) -> bool:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT 1 FROM node_listings WHERE node_uid=? AND price>0 AND status IN ('active','reserved','sold') LIMIT 1", (node_uid,))
        return bool(cur.fetchone())


def list_orders(buyer: str, limit: int = 50) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_market_orders WHERE buyer_sases_id=? ORDER BY id DESC LIMIT ?", (buyer, int(limit)))
        return [dict(r) for r in cur.fetchall()]


def quote_listing(listing_id: str) -> dict:
    ensure_schema()
    l = _listing(listing_id)
    if not l or l.get("status") != "active":
        raise ValueError("listing not active")
    import os
    price = float(l.get("price") or 0)
    bps = max(0, min(2000, int(os.environ.get("SASES_MARKET_FEE_BPS", "500") or 500)))
    fee = round(price * bps / 10000.0, 6)
    return {"listing_id": listing_id, "node_uid": l["node_uid"], "seller_sases_id": l["seller_sases_id"],
            "price": price, "fee_bps": bps, "fee": fee, "total": price, "seller_net": round(price - fee, 6)}
