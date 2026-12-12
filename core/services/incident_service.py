"""Structured child-agent incidents for main-AGI triage."""
from __future__ import annotations

import json
import time
from core.db import db_cursor


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute(
            """CREATE TABLE IF NOT EXISTS execution_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT NOT NULL,
                attempt INTEGER NOT NULL,
                path TEXT NOT NULL,
                tool TEXT,
                status TEXT NOT NULL,
                error_code TEXT,
                evidence TEXT,
                next_action TEXT,
                created_at TEXT NOT NULL)"""
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS agent_incidents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                parent_run_id TEXT,
                child_run_id TEXT,
                agent_id TEXT,
                status TEXT NOT NULL,
                error_code TEXT NOT NULL,
                retryable INTEGER NOT NULL DEFAULT 0,
                attempts INTEGER NOT NULL DEFAULT 1,
                evidence TEXT,
                context_needed TEXT,
                suggested_action TEXT,
                created_at TEXT NOT NULL
            )
            """
        )


def record(parent_run_id="", child_run_id="", agent_id="", status="failed",
           error_code="E_UNKNOWN", retryable=False, attempts=1, evidence="",
           context_needed=None, suggested_action="") -> int:
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO agent_incidents(parent_run_id,child_run_id,agent_id,status,error_code,"
            "retryable,attempts,evidence,context_needed,suggested_action,created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (str(parent_run_id or ""), str(child_run_id or ""), str(agent_id or ""),
             str(status), str(error_code), 1 if retryable else 0, int(attempts or 1),
             str(evidence or "")[:4000],
             json.dumps(context_needed or [], ensure_ascii=False), str(suggested_action or ""),
             _now()),
        )
        return int(cur.lastrowid)


def list_for_parent(parent_run_id, limit=5) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute(
            "SELECT * FROM agent_incidents WHERE parent_run_id=? ORDER BY id DESC LIMIT ?",
            (str(parent_run_id or ""), int(limit)),
        )
        return [dict(r) for r in cur.fetchall()]

def allow_retry(child_run_id, max_retries=1) -> bool:
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute("CREATE TABLE IF NOT EXISTS agent_retry_guard (child_run_id TEXT PRIMARY KEY, retries INTEGER NOT NULL DEFAULT 0)")
        cur.execute("SELECT retries FROM agent_retry_guard WHERE child_run_id=?", (str(child_run_id),))
        row = cur.fetchone()
        used = int(row["retries"] if isinstance(row, dict) else row[0]) if row else 0
        if used >= int(max_retries):
            return False
        cur.execute("INSERT INTO agent_retry_guard(child_run_id,retries) VALUES(?,1) "
                    "ON CONFLICT(child_run_id) DO UPDATE SET retries=retries+1", (str(child_run_id),))
        return True


def record_attempt(task_id, path, tool="", status="failed", error_code="", evidence="", next_action=""):
    """Append one execution attempt so blocked decisions have evidence."""
    ensure_schema()
    with db_cursor(commit=True) as cur:
        cur.execute(
            """CREATE TABLE IF NOT EXISTS execution_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT NOT NULL,
                attempt INTEGER NOT NULL,
                path TEXT NOT NULL,
                tool TEXT,
                status TEXT NOT NULL,
                error_code TEXT,
                evidence TEXT,
                next_action TEXT,
                created_at TEXT NOT NULL)"""
        )
        cur.execute("SELECT COUNT(*) FROM execution_attempts WHERE task_id=?", (str(task_id or ""),))
        row = cur.fetchone()
        attempt = int(row["COUNT(*)"] if isinstance(row, dict) else row[0]) + 1
        cur.execute(
            "INSERT INTO execution_attempts(task_id,attempt,path,tool,status,error_code,evidence,next_action,created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (str(task_id or ""), attempt, str(path or ""), str(tool or ""), str(status),
             str(error_code or ""), str(evidence or "")[:2000], str(next_action or ""), _now()),
        )
        return attempt


def can_report_blocked(task_id) -> bool:
    """Do not let a main agent tell the user 'cannot' after one attempt."""
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT COUNT(*), COUNT(DISTINCT path), MAX(evidence) FROM execution_attempts WHERE task_id=?",
                    (str(task_id or ""),))
        row = cur.fetchone()
        count = int(row[0] if not isinstance(row, dict) else row["COUNT(*)"])
        paths = int(row[1] if not isinstance(row, dict) else row["COUNT(DISTINCT path)"])
        evidence = (row[2] if not isinstance(row, dict) else row["MAX(evidence)"]) or ""
        cur.execute("SELECT COUNT(*) FROM agent_incidents WHERE parent_run_id=?", (str(task_id or ""),))
        inc = cur.fetchone()
        incidents = int(inc[0] if not isinstance(inc, dict) else inc["COUNT(*)"])
    return bool(count >= 2 and paths >= 2 and evidence.strip() and incidents >= 1)
