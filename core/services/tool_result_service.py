"""Tool result verification and quorum."""
from __future__ import annotations

import hashlib
import json
import time

from core.db import db_cursor
from core.services import tool_server_service


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS tool_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                server_id TEXT NOT NULL,
                task_id TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                signature TEXT NOT NULL,
                status TEXT NOT NULL,
                result_hash TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
        """)


def submit(server_id: str, task_id: str, payload: dict, signature: str) -> dict:
    ensure_schema()
    s = tool_server_service.get(server_id)
    if not s:
        raise KeyError("server not found")
    valid = tool_server_service.verify_result(str(s.get("public_key") or ""), signature, payload)
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    h = hashlib.sha256(raw).hexdigest()
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO tool_results(server_id,task_id,payload_json,signature,status,result_hash,created_at) VALUES(?,?,?,?,?,?,?)",
                    (server_id, task_id, json.dumps(payload, ensure_ascii=False), signature, "valid" if valid else "invalid", h if valid else "", now))
    return {"ok": valid, "status": "valid" if valid else "invalid", "result_hash": h if valid else ""}


def quorum(task_id: str, min_matches: int = 2) -> dict:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT server_id,result_hash FROM tool_results WHERE task_id=? AND status='valid' ORDER BY id", (task_id,))
        rows = cur.fetchall()
    counts: dict[str, set] = {}
    for r in rows:
        counts.setdefault(str(r["result_hash"]), set()).add(str(r["server_id"]))
    for h, servers in counts.items():
        if len(servers) >= int(min_matches):
            return {"ok": True, "quorum": True, "result_hash": h, "servers": sorted(servers)}
    return {"ok": False, "quorum": False, "matches": {h: len(v) for h, v in counts.items()}}
