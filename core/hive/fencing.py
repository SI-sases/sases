"""Cluster fencing primitive: one leader lease + monotonic epoch.

This is the accounting gate for Hive writes. Business routes can call
validate_leader() before accepting a mutation.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from core.db import db_cursor


def _ensure(cur):
    cur.execute("""CREATE TABLE IF NOT EXISTS cluster_meta (
        id INTEGER PRIMARY KEY CHECK (id=1),
        epoch INTEGER NOT NULL DEFAULT 0,
        leader_id TEXT NOT NULL DEFAULT '',
        lease_until TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '')""")


def state() -> dict:
    with db_cursor() as cur:
        _ensure(cur)
        cur.execute("SELECT epoch,leader_id,lease_until,updated_at FROM cluster_meta WHERE id=1")
        row = cur.fetchone()
        if not row:
            return {"epoch": 0, "leader_id": "", "lease_until": "", "active": False}
        d = dict(row)
        d["active"] = bool(d["leader_id"] and d["lease_until"] and d["lease_until"] > datetime.now().isoformat())
        return d


def acquire(node_id: str, ttl_seconds: int = 30) -> dict:
    now = datetime.now()
    lease = (now + timedelta(seconds=max(1, int(ttl_seconds)))).isoformat()
    with db_cursor(commit=True) as cur:
        _ensure(cur)
        cur.execute("SELECT epoch,leader_id,lease_until FROM cluster_meta WHERE id=1")
        row = cur.fetchone()
        epoch = int(row["epoch"]) if row else 0
        active = bool(row and row["lease_until"] and row["lease_until"] > now.isoformat())
        if active and row["leader_id"] != str(node_id):
            return {"ok": False, "error": "leader lease held", "leader_id": row["leader_id"], "epoch": epoch}
        epoch = epoch + 1
        cur.execute("""INSERT INTO cluster_meta(id,epoch,leader_id,lease_until,updated_at)
                       VALUES(1,?,?,?,?)
                       ON CONFLICT(id) DO UPDATE SET epoch=excluded.epoch,leader_id=excluded.leader_id,
                       lease_until=excluded.lease_until,updated_at=excluded.updated_at""",
                    (epoch, str(node_id), lease, now.isoformat()))
    return {"ok": True, "epoch": epoch, "leader_id": str(node_id), "lease_until": lease}


def validate(node_id: str, epoch: int) -> bool:
    s = state()
    return bool(s["active"] and s["leader_id"] == str(node_id) and int(s["epoch"]) == int(epoch))


def step_down(node_id: str) -> dict:
    with db_cursor(commit=True) as cur:
        _ensure(cur)
        cur.execute("UPDATE cluster_meta SET leader_id='',lease_until='',updated_at=? WHERE id=1 AND leader_id=?",
                    (datetime.now().isoformat(), str(node_id)))
    return {"ok": True}


def apply_state(node_id: str, epoch: int, lease_until: str) -> dict:
    now = datetime.now().isoformat()
    with db_cursor(commit=True) as cur:
        _ensure(cur)
        cur.execute("""INSERT INTO cluster_meta(id,epoch,leader_id,lease_until,updated_at)
                       VALUES(1,?,?,?,?)
                       ON CONFLICT(id) DO UPDATE SET epoch=excluded.epoch,leader_id=excluded.leader_id,
                       lease_until=excluded.lease_until,updated_at=excluded.updated_at""",
                    (int(epoch), str(node_id), str(lease_until), now))
    return state()


def rejection(method: str, path: str, node_id: str):
    """Return fence state when a business write must be rejected, else None."""
    if method.upper() not in ("POST", "PUT", "PATCH", "DELETE"):
        return None
    if str(path).startswith("/hive/"):
        return None
    s = state()
    if s.get("active") and s.get("leader_id") != str(node_id):
        return s
    return None
