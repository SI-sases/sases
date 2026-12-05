"""Versioned subagent prompts: draft -> active -> rolled back."""
from __future__ import annotations
from ..db import db_cursor


def create_draft(role, content, reason=""):
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT COALESCE(MAX(version),0)+1 FROM prompt_versions WHERE role=?", (role,))
        version = cur.fetchone()[0]
        cur.execute("INSERT INTO prompt_versions(role,version,content,reason,status) VALUES (?,?,?,?,'draft')",
                    (role, version, content, reason))
        return {"id": cur.lastrowid, "role": role, "version": version, "status": "draft"}


def active(role):
    with db_cursor() as cur:
        cur.execute("SELECT * FROM prompt_versions WHERE role=? AND status='active' ORDER BY version DESC LIMIT 1", (role,))
        row = cur.fetchone()
        return dict(row) if row else None


def activate(prompt_id):
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT role FROM prompt_versions WHERE id=?", (int(prompt_id),))
        row = cur.fetchone()
        if not row:
            return False
        role = row["role"]
        cur.execute("UPDATE prompt_versions SET status='rolled_back' WHERE role=? AND status='active'", (role,))
        cur.execute("UPDATE prompt_versions SET status='active' WHERE id=?", (int(prompt_id),))
        return True


def rollback(role, version=None):
    with db_cursor(commit=True) as cur:
        if version is None:
            cur.execute("UPDATE prompt_versions SET status='rolled_back' WHERE role=? AND status='active'", (role,))
        else:
            cur.execute("UPDATE prompt_versions SET status='active' WHERE role=? AND version=?", (role, int(version)))
        return cur.rowcount > 0


def canary(prompt_id, threshold=0.9):
    from . import eval_service
    if not eval_service.passed(prompt_id, threshold):
        return False
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT role FROM prompt_versions WHERE id=?", (int(prompt_id),))
        row = cur.fetchone()
        if not row:
            return False
        role = row["role"]
        cur.execute("UPDATE prompt_versions SET status='rolled_back' WHERE role=? AND status='canary'", (role,))
        cur.execute("UPDATE prompt_versions SET status='canary' WHERE id=?", (int(prompt_id),))
        return True


def active_or_canary(role):
    with db_cursor() as cur:
        cur.execute("SELECT * FROM prompt_versions WHERE role=? AND status IN ('active','canary') ORDER BY CASE status WHEN 'canary' THEN 0 ELSE 1 END, version DESC LIMIT 1", (role,))
        row = cur.fetchone()
        return dict(row) if row else None


def record_result(prompt_id, ok, min_runs=20, max_fail_rate=0.2):
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO prompt_canary_stats(prompt_version_id,ok,failed) VALUES (?,?,?) "
                    "ON CONFLICT(prompt_version_id) DO UPDATE SET ok=ok+excluded.ok, failed=failed+excluded.failed, updated_at=CURRENT_TIMESTAMP",
                    (int(prompt_id), 1 if ok else 0, 0 if ok else 1))
        cur.execute("SELECT ok,failed FROM prompt_canary_stats WHERE prompt_version_id=?", (int(prompt_id),))
        row = cur.fetchone()
        total = int(row["ok"] or 0) + int(row["failed"] or 0)
        if total >= int(min_runs) and int(row["failed"] or 0) / total > float(max_fail_rate):
            cur.execute("UPDATE prompt_versions SET status='rolled_back' WHERE id=? AND status='canary'", (int(prompt_id),))
            return True
    return False
