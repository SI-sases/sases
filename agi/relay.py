"""Local feedback relay: cache first, forward to the central outbox."""
from __future__ import annotations

import json
import socket
import sqlite3
import time
import urllib.request


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS relay_feedback ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, correlation_id TEXT, node_id TEXT, "
        "client_id TEXT, tenant_id TEXT, severity TEXT, message TEXT, "
        "status TEXT NOT NULL DEFAULT 'pending', created_at INTEGER NOT NULL, "
        "forwarded_at INTEGER)"
    )
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS uniq_relay_corr "
                 "ON relay_feedback(correlation_id)")
    conn.commit()


def submit(conn: sqlite3.Connection, body: dict) -> dict:
    ensure_schema(conn)
    corr = str(body.get("correlation_id") or "")
    if not corr:
        corr = f"relay:{socket.gethostname()}:{int(time.time() * 1000)}"
    if conn.execute("SELECT id FROM relay_feedback WHERE correlation_id=?", (corr,)).fetchone():
        return {"ok": True, "duplicate": True, "correlation_id": corr}
    conn.execute("INSERT INTO relay_feedback(correlation_id,node_id,client_id,tenant_id,"
                 "severity,message,created_at) VALUES(?,?,?,?,?,?,?)",
                 (corr, str(body.get("node_id") or ""), str(body.get("client_id") or ""),
                  str(body.get("tenant_id") or ""), str(body.get("severity") or "high"),
                  str(body.get("message") or ""), int(time.time())))
    conn.commit()
    return {"ok": True, "correlation_id": corr}


def _forward_one(server: str, token: str, body: dict) -> bool:
    req = urllib.request.Request(
        server.rstrip("/") + "/feedback/report",
        data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json",
                 "X-SASES-AGI-Token": token})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=15) as resp:
            return 200 <= resp.status < 300
    except Exception:
        return False


def forward(conn: sqlite3.Connection, server: str, token: str,
            limit: int = 20) -> int:
    ensure_schema(conn)
    rows = conn.execute("SELECT id,correlation_id,node_id,client_id,tenant_id,"
                        "severity,message FROM relay_feedback "
                        "WHERE status='pending' ORDER BY id LIMIT ?", (limit,)).fetchall()
    sent = 0
    for row in rows:
        body = {"correlation_id": row[1], "node_id": row[2], "client_id": row[3],
                "tenant_id": row[4], "severity": row[5], "message": row[6]}
        if _forward_one(server, token, body):
            conn.execute("UPDATE relay_feedback SET status='forwarded',forwarded_at=? WHERE id=?",
                         (int(time.time()), row[0]))
            sent += 1
    conn.commit()
    return sent
