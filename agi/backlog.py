"""Priority backlog for autonomous SASES execution."""
from __future__ import annotations

import json
import sqlite3
import time

STATUSES = {"queued", "claiming", "running", "waiting_approval", "blocked",
            "skipped", "done", "failed", "verifying"}


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS agi_backlog (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            goal TEXT NOT NULL,
            steps_json TEXT NOT NULL,
            priority INTEGER NOT NULL DEFAULT 0,
            urgency INTEGER NOT NULL DEFAULT 0,
            impact INTEGER NOT NULL DEFAULT 0,
            effort INTEGER NOT NULL DEFAULT 0,
            risk INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'queued',
            requires_account INTEGER NOT NULL DEFAULT 0,
            privacy_level TEXT NOT NULL DEFAULT 'normal',
            deadline INTEGER,
            attempts INTEGER NOT NULL DEFAULT 0,
            agent_id TEXT,
            blocked_reason TEXT,
            node_id TEXT NOT NULL DEFAULT 'local',
            requires_approval INTEGER NOT NULL DEFAULT 0,
            approval_id INTEGER,
            grant_action TEXT,
            verify INTEGER NOT NULL DEFAULT 0,
            verify_files TEXT,
            verify_tests TEXT,
            verify_health TEXT,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        )
        """
    )
    cols = {row[1] for row in conn.execute("PRAGMA table_info(agi_backlog)")}
    for name, ddl in (("node_id", "TEXT NOT NULL DEFAULT 'local'"),
                      ("requires_approval", "INTEGER NOT NULL DEFAULT 0"),
                      ("approval_id", "INTEGER"), ("grant_action", "TEXT"),
                      ("verify", "INTEGER NOT NULL DEFAULT 0"), ("verify_files", "TEXT"),
                      ("verify_tests", "TEXT"), ("verify_health", "TEXT")):
        if name not in cols:
            conn.execute(f"ALTER TABLE agi_backlog ADD COLUMN {name} {ddl}")
    conn.commit()


def score(task: dict) -> int:
    return (int(task.get("urgency") or 0) * 40 + int(task.get("impact") or 0) * 30
            + int(task.get("priority") or 0) * 20 - int(task.get("effort") or 0) * 10
            - int(task.get("risk") or 0) * 20)


def add(conn: sqlite3.Connection, goal: str, steps: list[dict], **kwargs) -> int:
    ensure_schema(conn)
    now = int(time.time())
    cur = conn.execute(
        "INSERT INTO agi_backlog(goal,steps_json,priority,urgency,impact,effort,risk,"
        "requires_account,privacy_level,deadline,node_id,requires_approval,grant_action,"
        "verify,verify_files,verify_tests,verify_health,created_at,updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (goal, json.dumps(steps, ensure_ascii=False), int(kwargs.get("priority") or 0),
         int(kwargs.get("urgency") or 0), int(kwargs.get("impact") or 0),
         int(kwargs.get("effort") or 0), int(kwargs.get("risk") or 0),
         1 if kwargs.get("requires_account") else 0,
         str(kwargs.get("privacy_level") or "normal"),
         kwargs.get("deadline"), str(kwargs.get("node_id") or "local"),
         1 if kwargs.get("requires_approval") else 0,
         str(kwargs.get("grant_action") or ""),
         1 if kwargs.get("verify") else 0,
         json.dumps(kwargs.get("verify_files") or [], ensure_ascii=False) if kwargs.get("verify_files") else "",
         json.dumps(kwargs.get("verify_tests") or [], ensure_ascii=False) if kwargs.get("verify_tests") else "",
         str(kwargs.get("verify_health") or ""), now, now),
    )
    conn.commit()
    return int(cur.lastrowid)


def list_ready(conn: sqlite3.Connection, limit: int = 20) -> list[dict]:
    ensure_schema(conn)
    rows = conn.execute(
        "SELECT * FROM agi_backlog WHERE status='queued' ORDER BY id ASC LIMIT ?",
        (max(1, min(limit, 100)),),
    ).fetchall()
    keys = [d[0] for d in conn.execute("SELECT * FROM agi_backlog LIMIT 0").description]
    out = [dict(zip(keys, row)) for row in rows]
    return sorted(out, key=lambda r: (-score(r), r.get("deadline") or 10**12, r["id"]))


def set_status(conn: sqlite3.Connection, task_id: int, status: str,
               agent_id: str = "", reason: str = "", approval_id: int | None = None) -> None:
    if status not in STATUSES:
        raise ValueError(f"invalid backlog status: {status}")
    ensure_schema(conn)
    conn.execute(
        "UPDATE agi_backlog SET status=?,agent_id=COALESCE(NULLIF(?,''),agent_id),"
        "blocked_reason=?,approval_id=COALESCE(?,approval_id),updated_at=? WHERE id=?",
        (status, agent_id, reason, approval_id, int(time.time()), task_id),
    )
    conn.commit()


def get(conn: sqlite3.Connection, task_id: int) -> dict | None:
    ensure_schema(conn)
    row = conn.execute("SELECT * FROM agi_backlog WHERE id=?", (task_id,)).fetchone()
    if not row:
        return None
    keys = [d[0] for d in conn.execute("SELECT * FROM agi_backlog LIMIT 0").description]
    return dict(zip(keys, row))


def list_status(conn: sqlite3.Connection, status: str, limit: int = 50) -> list[dict]:
    all_rows = []
    ensure_schema(conn)
    rows = conn.execute("SELECT * FROM agi_backlog WHERE status=? ORDER BY id ASC LIMIT ?",
                        (status, max(1, min(limit, 200)))).fetchall()
    keys = [d[0] for d in conn.execute("SELECT * FROM agi_backlog LIMIT 0").description]
    return [dict(zip(keys, row)) for row in rows]


def claim(conn: sqlite3.Connection, task_id: int) -> bool:
    ensure_schema(conn)
    cur = conn.execute(
        "UPDATE agi_backlog SET status='claiming',updated_at=? WHERE id=? AND status='queued'",
        (int(time.time()), task_id),
    )
    conn.commit()
    return cur.rowcount > 0


def reap_claims(conn: sqlite3.Connection, older_seconds: int = 300) -> int:
    ensure_schema(conn)
    cur = conn.execute(
        "UPDATE agi_backlog SET status='queued',updated_at=? "
        "WHERE status='claiming' AND updated_at<?",
        (int(time.time()), int(time.time()) - max(30, older_seconds)),
    )
    conn.commit()
    return cur.rowcount


def set_priority(conn: sqlite3.Connection, task_id: int, value: int) -> bool:
    ensure_schema(conn)
    cur = conn.execute("UPDATE agi_backlog SET priority=?,updated_at=? WHERE id=?",
                       (int(value), int(time.time()), task_id))
    conn.commit()
    return cur.rowcount > 0


def retry(conn: sqlite3.Connection, task_id: int) -> bool:
    ensure_schema(conn)
    cur = conn.execute(
        "UPDATE agi_backlog SET status='queued',blocked_reason=NULL,updated_at=? WHERE id=?",
        (int(time.time()), task_id))
    conn.commit()
    return cur.rowcount > 0


def skip(conn: sqlite3.Connection, task_id: int, reason: str = "manual_skip") -> bool:
    ensure_schema(conn)
    cur = conn.execute("UPDATE agi_backlog SET status='skipped',blocked_reason=?,updated_at=? WHERE id=?",
                       (reason, int(time.time()), task_id))
    conn.commit()
    return cur.rowcount > 0


def list_recent(conn: sqlite3.Connection, limit: int = 100) -> list[dict]:
    ensure_schema(conn)
    rows = conn.execute("SELECT * FROM agi_backlog ORDER BY id DESC LIMIT ?",
                        (max(1, min(limit, 500)),)).fetchall()
    keys = [d[0] for d in conn.execute("SELECT * FROM agi_backlog LIMIT 0").description]
    return [dict(zip(keys, row)) for row in rows]


def park(conn: sqlite3.Connection, task_id: int, reason: str = "parked") -> bool:
    ensure_schema(conn)
    cur = conn.execute("UPDATE agi_backlog SET status='blocked',blocked_reason=?,updated_at=? WHERE id=?",
                       (reason, int(time.time()), task_id))
    conn.commit()
    return cur.rowcount > 0
