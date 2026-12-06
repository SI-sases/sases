"""Client enrollment and scoped client tokens."""
from __future__ import annotations

import hashlib
import secrets
import sqlite3
import time


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS agi_clients ("
        "client_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, node_id TEXT, "
        "token_hash TEXT NOT NULL, version TEXT, status TEXT NOT NULL DEFAULT 'active', "
        "created_at INTEGER NOT NULL, last_seen INTEGER, expires_at INTEGER)"
    )
    cols = {row[1] for row in conn.execute("PRAGMA table_info(agi_clients)")}
    if "expires_at" not in cols:
        conn.execute("ALTER TABLE agi_clients ADD COLUMN expires_at INTEGER")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS agi_client_audit ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, client_id TEXT, tenant_id TEXT, "
        "action TEXT NOT NULL, detail TEXT, created_at INTEGER NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS agi_enrollments ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, code_hash TEXT UNIQUE NOT NULL, "
        "tenant_id TEXT NOT NULL, used INTEGER NOT NULL DEFAULT 0, client_id TEXT, "
        "created_at INTEGER NOT NULL, used_at INTEGER)"
    )
    conn.commit()


def audit(conn: sqlite3.Connection, client_id: str, tenant_id: str,
          action: str, detail: str = "") -> None:
    ensure_schema(conn)
    conn.execute("INSERT INTO agi_client_audit(client_id,tenant_id,action,detail,created_at) "
                 "VALUES(?,?,?,?,?)", (client_id, tenant_id, action, detail, int(time.time())))
    conn.commit()


def rotate(conn: sqlite3.Connection, token: str) -> dict:
    client = verify(conn, token)
    if not client:
        return {"ok": False, "error": "unauthorized"}
    new_token = secrets.token_urlsafe(32)
    conn.execute("UPDATE agi_clients SET token_hash=?,expires_at=? WHERE client_id=?",
                 (_hash(new_token), int(time.time()) + 30 * 86400, client["client_id"]))
    conn.commit()
    audit(conn, client["client_id"], client["tenant_id"], "rotate")
    return {"ok": True, "client_token": new_token}


def audit_log(conn: sqlite3.Connection, client_id: str = "", limit: int = 100,
              tenant_id: str = "") -> list[dict]:
    ensure_schema(conn)
    if client_id:
        rows = conn.execute("SELECT client_id,tenant_id,action,detail,created_at "
                            "FROM agi_client_audit WHERE client_id=? ORDER BY id DESC LIMIT ?",
                            (client_id, limit)).fetchall()
    elif tenant_id:
        rows = conn.execute("SELECT client_id,tenant_id,action,detail,created_at "
                            "FROM agi_client_audit WHERE tenant_id=? ORDER BY id DESC LIMIT ?",
                            (tenant_id, limit)).fetchall()
    else:
        rows = conn.execute("SELECT client_id,tenant_id,action,detail,created_at "
                            "FROM agi_client_audit ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    keys = ("client_id", "tenant_id", "action", "detail", "created_at")
    return [dict(zip(keys, row)) for row in rows]


def allow_report(conn: sqlite3.Connection, client_id: str, limit: int = 60,
                 window: int = 60, daily_limit: int = 2000) -> bool:
    ensure_schema(conn)
    count = conn.execute("SELECT COUNT(*) FROM agi_client_audit WHERE client_id=? "
                         "AND action='report' AND created_at>?",
                         (client_id, int(time.time()) - window)).fetchone()[0]
    day = conn.execute("SELECT COUNT(*) FROM agi_client_audit WHERE client_id=? "
                       "AND action='report' AND created_at>?",
                       (client_id, int(time.time()) - 86400)).fetchone()[0]
    return int(count) < limit and int(day) < daily_limit


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def create_enrollment(conn: sqlite3.Connection, tenant_id: str,
                      code: str = "") -> str:
    ensure_schema(conn)
    code = code or secrets.token_urlsafe(18)
    conn.execute("INSERT INTO agi_enrollments(code_hash,tenant_id,created_at) VALUES(?,?,?)",
                 (_hash(code), tenant_id, int(time.time())))
    conn.commit()
    return code


def enroll(conn: sqlite3.Connection, code: str, client_id: str,
           node_id: str = "", version: str = "") -> dict:
    ensure_schema(conn)
    row = conn.execute("SELECT id,tenant_id FROM agi_enrollments "
                       "WHERE code_hash=? AND used=0", (_hash(code),)).fetchone()
    if not row:
        return {"ok": False, "error": "invalid_enrollment"}
    token = secrets.token_urlsafe(32)
    conn.execute("INSERT INTO agi_clients(client_id,tenant_id,node_id,token_hash,version,created_at,last_seen,expires_at) "
                 "VALUES(?,?,?,?,?,?,?,?)",
                 (client_id, row[1], node_id, _hash(token), version,
                  int(time.time()), int(time.time()), int(time.time()) + 30 * 86400))
    conn.execute("UPDATE agi_enrollments SET used=1,client_id=?,used_at=? WHERE id=?",
                 (client_id, int(time.time()), row[0]))
    conn.commit()
    audit(conn, client_id, row[1], "enroll")
    return {"ok": True, "client_id": client_id, "tenant_id": row[1], "client_token": token}


def verify(conn: sqlite3.Connection, token: str) -> dict | None:
    ensure_schema(conn)
    if not token:
        return None
    row = conn.execute("SELECT client_id,tenant_id,node_id,version,status,expires_at "
                       "FROM agi_clients WHERE token_hash=?", (_hash(token),)).fetchone()
    if not row or row[4] != "active":
        return None
    if row[5] and int(row[5]) < int(time.time()):
        return None
    return {"client_id": row[0], "tenant_id": row[1], "node_id": row[2],
            "version": row[3], "status": row[4]}


def heartbeat(conn: sqlite3.Connection, token: str, version: str = "") -> dict:
    client = verify(conn, token)
    if not client:
        return {"ok": False, "error": "unauthorized"}
    conn.execute("UPDATE agi_clients SET version=COALESCE(NULLIF(?,''),version),"
                 "last_seen=? WHERE client_id=?",
                 (version, int(time.time()), client["client_id"]))
    conn.commit()
    audit(conn, client["client_id"], client["tenant_id"], "heartbeat")
    return {"ok": True, **client}


def list_clients(conn: sqlite3.Connection, tenant_id: str = "") -> list[dict]:
    ensure_schema(conn)
    if tenant_id:
        rows = conn.execute("SELECT client_id,tenant_id,node_id,version,status,last_seen "
                            "FROM agi_clients WHERE tenant_id=? ORDER BY client_id",
                            (tenant_id,)).fetchall()
    else:
        rows = conn.execute("SELECT client_id,tenant_id,node_id,version,status,last_seen "
                            "FROM agi_clients ORDER BY client_id").fetchall()
    keys = ("client_id", "tenant_id", "node_id", "version", "status", "last_seen")
    return [dict(zip(keys, row)) for row in rows]
