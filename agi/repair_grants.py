"""Time-bound grants for high-risk main-AGI repairs."""
from __future__ import annotations

import os
import sqlite3
import time


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS agi_repair_grants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            incident_id INTEGER NOT NULL,
            action TEXT NOT NULL,
            expires_at INTEGER NOT NULL,
            used_at INTEGER,
            created_at INTEGER NOT NULL
        )
        """
    )
    conn.commit()


def issue(conn: sqlite3.Connection, incident_id: int, action: str, ttl: int = 600) -> int:
    ensure_schema(conn)
    now = int(time.time())
    cur = conn.execute(
        "INSERT INTO agi_repair_grants(incident_id,action,expires_at,created_at) "
        "VALUES(?,?,?,?)", (incident_id, action, now + max(30, min(ttl, 3600)), now),
    )
    conn.commit()
    return int(cur.lastrowid)


def consume(conn: sqlite3.Connection, incident_id: int, action: str) -> bool:
    ensure_schema(conn)
    now = int(time.time())
    cur = conn.execute(
        "UPDATE agi_repair_grants SET used_at=? WHERE incident_id=? AND action=? "
        "AND used_at IS NULL AND expires_at>?",
        (now, incident_id, action, now),
    )
    conn.commit()
    return cur.rowcount > 0


def valid(conn: sqlite3.Connection, incident_id: int, action: str) -> bool:
    ensure_schema(conn)
    row = conn.execute(
        "SELECT 1 FROM agi_repair_grants WHERE incident_id=? AND action=? "
        "AND used_at IS NULL AND expires_at>? LIMIT 1",
        (incident_id, action, int(time.time())),
    ).fetchone()
    return row is not None


def request_approval(conn: sqlite3.Connection, incident_id: int, action: str,
                     args: dict | None = None) -> int:
    from . import approvals, incidents
    approval_id = approvals.create(conn, "repair:" + action, args or {},
                                   f"repair {action} for incident {incident_id}",
                                   risk="high")
    incidents.set_status(conn, incident_id, "waiting_approval")
    return approval_id


def gate(incident_id, action: str) -> dict | None:
    """Consume a grant when a high-risk repair carries an incident_id."""
    if not incident_id:
        if os.environ.get("SASES_HIGH_RISK_ALLOW_NO_INCIDENT") == "1":
            return None
        return {"ok": False, "error": "repair_approval_required",
                "action": action, "incident_id": 0}
    conn = sqlite3.connect(os.environ.get("SASES_AGI_DB", "data/agi.db"))
    try:
        ok = consume(conn, int(incident_id), action)
    finally:
        conn.close()
    if ok:
        return None
    return {"ok": False, "error": "repair_approval_required",
            "action": action, "incident_id": int(incident_id)}


def cleanup(conn: sqlite3.Connection) -> int:
    ensure_schema(conn)
    now = int(time.time())
    cur = conn.execute("DELETE FROM agi_repair_grants WHERE expires_at<=? OR used_at IS NOT NULL",
                       (now,))
    conn.commit()
    return cur.rowcount
