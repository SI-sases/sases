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
