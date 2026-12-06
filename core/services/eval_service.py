"""Minimal eval recording and canary gate for prompt versions."""
from __future__ import annotations
from ..db import db_cursor


def record(prompt_version_id, passed, failed, details=""):
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO eval_runs(prompt_version_id,passed,failed,details) VALUES (?,?,?,?)",
                    (int(prompt_version_id), int(passed), int(failed), str(details)[:20000]))
        return cur.lastrowid


def latest(prompt_version_id):
    with db_cursor() as cur:
        cur.execute("SELECT * FROM eval_runs WHERE prompt_version_id=? ORDER BY id DESC LIMIT 1", (int(prompt_version_id),))
        row = cur.fetchone()
        return dict(row) if row else None


def passed(prompt_version_id, threshold=0.9):
    row = latest(prompt_version_id)
    if not row:
        return False
    total = int(row.get("passed") or 0) + int(row.get("failed") or 0)
    if total <= 0:
        return False
    return int(row.get("passed") or 0) / total >= float(threshold)


def create_case(role, input_text, expected="", acceptance=""):
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO eval_cases(role,input,expected,acceptance) VALUES (?,?,?,?)",
                    (str(role), str(input_text), str(expected), str(acceptance)))
        return cur.lastrowid


def list_cases(role=None, active_only=True):
    with db_cursor() as cur:
        sql = "SELECT * FROM eval_cases"
        args = []
        where = []
        if role:
            where.append("role=?")
            args.append(role)
        if active_only:
            where.append("active=1")
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY id DESC LIMIT 500"
        cur.execute(sql, args)
        return [dict(r) for r in cur.fetchall()]
