"""Tool server registry: capability, trust, stake, signed results."""
from __future__ import annotations

import json
import secrets
import time

from core.db import db_cursor

LEVELS = {"trusted", "verified", "probation", "untrusted"}


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS tool_servers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                server_id TEXT UNIQUE NOT NULL,
                owner_sases_id TEXT NOT NULL DEFAULT '',
                name TEXT NOT NULL DEFAULT '',
                public_key TEXT NOT NULL DEFAULT '',
                endpoint TEXT NOT NULL DEFAULT '',
                capabilities TEXT NOT NULL DEFAULT '[]',
                stake REAL NOT NULL DEFAULT 0,
                trust_level TEXT NOT NULL DEFAULT 'probation',
                status TEXT NOT NULL DEFAULT 'active',
                score REAL NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                last_seen TEXT NOT NULL DEFAULT ''
            )
        """)


def _row(r) -> dict:
    d = dict(r)
    try: d["capabilities"] = json.loads(d.get("capabilities") or "[]")
    except Exception: d["capabilities"] = []
    return d


def register(owner_sases_id: str, name: str, public_key: str = "", endpoint: str = "", capabilities: list | None = None, stake: float = 0) -> dict:
    ensure_schema()
    if not name.strip():
        raise ValueError("name required")
    sid = "ts_" + secrets.token_hex(8)
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO tool_servers(server_id,owner_sases_id,name,public_key,endpoint,capabilities,stake,trust_level,status,created_at,last_seen) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (sid, owner_sases_id, name.strip(), public_key, endpoint, json.dumps(capabilities or [], ensure_ascii=False), float(stake), "probation", "active", now, now))
    return get(sid) or {}


def get(server_id: str) -> dict | None:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM tool_servers WHERE server_id=?", (server_id,))
        r = cur.fetchone()
        return _row(r) if r else None


def list_servers(capability: str = "") -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM tool_servers WHERE status='active' ORDER BY score DESC, created_at DESC")
        items = [_row(r) for r in cur.fetchall()]
    if capability:
        items = [x for x in items if capability in (x.get("capabilities") or [])]
    return items


def set_trust(server_id: str, trust_level: str, stake: float | None = None) -> dict:
    if trust_level not in LEVELS:
        raise ValueError("invalid trust_level")
    if not get(server_id):
        raise KeyError("server not found")
    with db_cursor(commit=True) as cur:
        if stake is None:
            cur.execute("UPDATE tool_servers SET trust_level=? WHERE server_id=?", (trust_level, server_id))
        else:
            cur.execute("UPDATE tool_servers SET trust_level=?,stake=? WHERE server_id=?", (trust_level, float(stake), server_id))
    return get(server_id) or {}


def verify_result(public_key: str, signature: str, payload: dict) -> bool:
    from core.node import identity
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return identity.verify(public_key, signature, raw)


def invoke(server_id: str, task_id: str, tool: str, params: dict | None = None, timeout: float = 15) -> dict:
    s = get(server_id)
    if not s:
        raise KeyError("server not found")
    endpoint = str(s.get("endpoint") or "").rstrip("/")
    if not endpoint:
        raise ValueError("server endpoint missing")
    import httpx
    payload = {"task_id": task_id, "tool": tool, "params": params or {}, "server_id": server_id}
    with httpx.Client(timeout=timeout, trust_env=False) as client:
        r = client.post(endpoint + "/invoke", json=payload)
    if r.status_code != 200:
        raise ValueError("tool server HTTP " + str(r.status_code))
    data = r.json()
    out = data.get("payload")
    sig = str(data.get("signature") or "")
    if not isinstance(out, dict) or not sig:
        raise ValueError("invalid tool response")
    if not verify_result(str(s.get("public_key") or ""), sig, out):
        raise ValueError("invalid tool result signature")
    import hashlib
    h = hashlib.sha256(json.dumps(out, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    return {"server_id": server_id, "payload": out, "signature": sig, "result_hash": h}


def invoke_quorum(server_ids: list[str], task_id: str, tool: str, params: dict | None = None, quorum: int = 2) -> dict:
    if not server_ids:
        raise ValueError("tool_server_ids required")
    results = []
    errors = []
    for sid in server_ids:
        try:
            results.append(invoke(sid, task_id, tool, params))
        except Exception as exc:
            errors.append({"server_id": sid, "error": str(exc)})
    counts: dict[str, list] = {}
    for r in results:
        counts.setdefault(r["result_hash"], []).append(r)
    for h, rows in counts.items():
        if len(rows) >= int(quorum):
            return {"ok": True, "quorum": True, "result_hash": h, "payload": rows[0]["payload"], "servers": [x["server_id"] for x in rows], "errors": errors}
    raise ValueError("tool quorum not reached: " + json.dumps({"matches": {h: len(v) for h, v in counts.items()}, "errors": errors}, ensure_ascii=False))
