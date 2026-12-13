"""Node trust registry: roles, trust levels, stake, score."""
from __future__ import annotations

import json
import time

from core.db import db_cursor

ROLES = {"official_trust", "large_hub", "small_hub", "tool_server", "observer"}
LEVELS = {"trusted", "verified", "probation", "untrusted"}


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS node_registry (
                node_id TEXT PRIMARY KEY,
                public_key TEXT DEFAULT '',
                url TEXT DEFAULT '',
                role TEXT DEFAULT 'observer',
                status TEXT DEFAULT 'unknown',
                first_seen TEXT DEFAULT '',
                last_seen TEXT DEFAULT '',
                master_epoch INTEGER DEFAULT 0,
                priority INTEGER DEFAULT 100
            )
        """)
        for col, ddl in (
            ("trust_level", "TEXT NOT NULL DEFAULT 'probation'"),
            ("score", "REAL NOT NULL DEFAULT 0"),
            ("stake", "REAL NOT NULL DEFAULT 0"),
            ("capabilities", "TEXT NOT NULL DEFAULT '[]'"),
            ("promoted_from", "TEXT NOT NULL DEFAULT ''"),
        ):
            try:
                cur.execute(f"ALTER TABLE node_registry ADD COLUMN {col} {ddl}")
            except Exception:
                pass


def _row(r) -> dict:
    d = dict(r)
    try:
        d["capabilities"] = json.loads(d.get("capabilities") or "[]")
    except Exception:
        d["capabilities"] = []
    return d


def upsert(node_id: str, public_key: str = "", url: str = "", role: str = "observer", trust_level: str = "probation", stake: float = 0, capabilities: list | None = None) -> dict:
    ensure_schema()
    node_id = (node_id or "").strip()
    if not node_id:
        raise ValueError("node_id required")
    if role not in ROLES:
        raise ValueError("invalid role")
    if trust_level not in LEVELS:
        raise ValueError("invalid trust_level")
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    caps = json.dumps(capabilities or [], ensure_ascii=False)
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT node_id FROM node_registry WHERE node_id=?", (node_id,))
        exists = cur.fetchone()
        if exists:
            cur.execute("UPDATE node_registry SET public_key=?,url=?,role=?,status='active',last_seen=?,trust_level=?,stake=?,capabilities=? WHERE node_id=?",
                        (public_key, url, role, now, trust_level, float(stake), caps, node_id))
        else:
            cur.execute("INSERT INTO node_registry(node_id,public_key,url,role,status,first_seen,last_seen,master_epoch,priority,trust_level,score,stake,capabilities) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (node_id, public_key, url, role, "active", now, now, 0, 100, trust_level, 0, float(stake), caps))
    return get(node_id) or {}


def get(node_id: str) -> dict | None:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_registry WHERE node_id=?", (node_id,))
        r = cur.fetchone()
        return _row(r) if r else None


def list_nodes(role: str = "", trust_level: str = "") -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        where = []
        params = []
        if role:
            where.append("role=?"); params.append(role)
        if trust_level:
            where.append("trust_level=?"); params.append(trust_level)
        sql = "SELECT * FROM node_registry" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY score DESC, last_seen DESC"
        cur.execute(sql, params)
        return [_row(r) for r in cur.fetchall()]


def heartbeat(node_id: str) -> dict:
    ensure_schema()
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE node_registry SET last_seen=?,status='active' WHERE node_id=?", (now, node_id))
        if cur.rowcount == 0:
            raise KeyError("node not found")
    return get(node_id) or {}


def demote(node_id: str, status: str = "degraded") -> dict:
    ensure_schema()
    if status not in ("degraded", "read_only", "offline", "active"):
        raise ValueError("invalid status")
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE node_registry SET status=? WHERE node_id=?", (status, node_id))
        if cur.rowcount == 0:
            raise KeyError("node not found")
    return get(node_id) or {}


def health(stale_seconds: int = 120) -> dict:
    ensure_schema()
    from datetime import datetime, timedelta
    cutoff = (datetime.now() - timedelta(seconds=int(stale_seconds))).strftime("%Y-%m-%dT%H:%M:%S")
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_registry")
        rows = [_row(r) for r in cur.fetchall()]
    stale = [r for r in rows if str(r.get("last_seen") or "") < cutoff and r.get("status") == "active"]
    return {"nodes": len(rows), "stale": len(stale), "stale_nodes": [r["node_id"] for r in stale]}


def sweep_stale(stale_seconds: int = 120) -> dict:
    """Mark active nodes with stale heartbeats as degraded."""
    ensure_schema()
    from datetime import datetime, timedelta
    cutoff = (datetime.now() - timedelta(seconds=int(stale_seconds))).strftime("%Y-%m-%dT%H:%M:%S")
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT node_id FROM node_registry WHERE status='active' AND (last_seen='' OR last_seen<?)", (cutoff,))
        stale = [str(r["node_id"]) for r in cur.fetchall()]
        if stale:
            cur.executemany("UPDATE node_registry SET status='degraded' WHERE node_id=?", [(x,) for x in stale])
    return {"degraded": stale, "count": len(stale)}


def promote_hub() -> dict:
    """If no active large hub exists, promote the best small hub."""
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT node_id FROM node_registry WHERE role IN ('official_trust','large_hub') AND status='active' LIMIT 1")
        if cur.fetchone():
            return {"promoted": "", "reason": "active large hub exists"}
        cur.execute("SELECT node_id FROM node_registry WHERE role='small_hub' AND status='active' ORDER BY score DESC, last_seen DESC LIMIT 1")
        r = cur.fetchone()
    if not r:
        return {"promoted": "", "reason": "no active small hub"}
    node_id = str(r["node_id"])
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE node_registry SET role='large_hub',promoted_from='small_hub' WHERE node_id=?", (node_id,))
    return {"promoted": node_id, "reason": "no active large hub"}


def cluster_state() -> dict:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM node_registry WHERE role IN ('official_trust','large_hub') AND status='active'")
        large = int(cur.fetchone()[0] or 0)
        cur.execute("SELECT COUNT(*) FROM node_registry WHERE role='small_hub' AND status='active'")
        small = int(cur.fetchone()[0] or 0)
    try:
        from core import config as _cfg
        has_peers = bool(getattr(_cfg, "HIVE_PEERS", None))
    except Exception:
        has_peers = False
    if not large and not small and not has_peers:
        return {"mode": "normal", "large_hubs": 0, "small_hubs": 0, "standalone": True}
    mode = "normal" if large else ("degraded" if small else "read_only")
    return {"mode": mode, "large_hubs": large, "small_hubs": small, "standalone": False}


def recover_hubs() -> dict:
    """Demote auto-promoted hubs once an official trust hub is active again."""
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT COUNT(*) FROM node_registry WHERE role='official_trust' AND status='active'")
        official = int(cur.fetchone()[0] or 0)
        if not official:
            return {"demoted": [], "reason": "official trust hub not active"}
        cur.execute("SELECT node_id FROM node_registry WHERE role='large_hub' AND promoted_from='small_hub'")
        rows = [str(r["node_id"]) for r in cur.fetchall()]
        if rows:
            cur.executemany("UPDATE node_registry SET role='small_hub',promoted_from='' WHERE node_id=?", [(x,) for x in rows])
    return {"demoted": rows, "reason": "official trust hub recovered"}
