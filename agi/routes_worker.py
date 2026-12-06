"""Worker status / heartbeat routes."""
from __future__ import annotations

import json
import sqlite3
import time

from . import node_health, worker


def handle_get(handler, path: str) -> bool:
    if not (path.startswith("/local-worker/status") or path.startswith("/worker/status")):
        return False
    conn = sqlite3.connect(handler.agi.db_path)
    try:
        rows = worker.status(conn)
        try:
            counts = {str(r[0]): int(r[1]) for r in conn.execute(
                "SELECT status,COUNT(*) FROM agi_agents GROUP BY status").fetchall()}
        except Exception:
            counts = {}
        if path.startswith("/local-worker/status"):
            rows = [w for w in rows if str(w.get("owner") or "").startswith("local")]
            handler._send(200, {"workers": rows, "counts": counts})
        else:
            handler._send(200, {"workers": rows, "counts": counts})
    finally:
        conn.close()
    return True


def handle_post(handler, path: str, body: dict) -> bool:
    if path == "/local/heartbeat":
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            conn.execute("CREATE TABLE IF NOT EXISTS agi_local_heartbeat ("
                         "node_id TEXT PRIMARY KEY,last_seen INTEGER,metrics_json TEXT)")
            metrics = body.get("metrics") or {}
            conn.execute("INSERT INTO agi_local_heartbeat(node_id,last_seen,metrics_json) "
                         "VALUES('local',?,?) ON CONFLICT(node_id) DO UPDATE SET "
                         "last_seen=excluded.last_seen,metrics_json=excluded.metrics_json",
                         (int(time.time()), json.dumps(metrics, ensure_ascii=False)))
            conn.execute(
                "INSERT INTO agi_nodes(node_id,scope,kind,role,version,health,last_seen) "
                "VALUES('local','local','client','sub',?,'ok',strftime('%s','now')) "
                "ON CONFLICT(node_id) DO UPDATE SET version=excluded.version,"
                "health='ok',last_seen=excluded.last_seen",
                (str(metrics.get("version") or ""),))
            conn.commit()
            node_health.restore_offline_queued(conn)
        finally:
            conn.close()
        handler._send(200, {"ok": True})
        return True
    if path == "/local-worker/status":
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            worker.record_status(conn, str(body.get("owner") or "local-worker"), {
                "ok": True,
                "current_agent": body.get("current_agent"),
                "claimed": body.get("claimed"),
                "metrics": body.get("metrics") or {},
            })
            handler._send(200, {"ok": True})
        finally:
            conn.close()
        return True
    if path == "/worker/run":
        conn = sqlite3.connect(handler.agi.db_path)
        conn.row_factory = sqlite3.Row
        try:
            result = worker.run_once(conn, handler.agi.registry, "server-worker", "", exclude_local=True)
            handler._send(200, result)
        finally:
            conn.close()
        return True
    return False
