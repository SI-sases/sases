"""Turn optimizer findings into approval-gated backlog tasks."""
from __future__ import annotations

import sqlite3

from . import backlog, optimizer


def enqueue(conn: sqlite3.Connection, limit: int = 3) -> list[int]:
    backlog.ensure_schema(conn)
    result = optimizer.analyze(conn)
    created = []
    for item in (result.get("suggestions") or [])[:limit]:
        goal = f"优化: {item.get('failure_type')}: {item.get('suggestion')}"
        row = conn.execute(
            "SELECT id FROM agi_backlog WHERE goal=? AND status IN ('queued','waiting_approval','running') LIMIT 1",
            (goal,)).fetchone()
        if row:
            continue
        tid = backlog.add(
            conn, goal,
            [{"tool": "shell.run", "args": {"command": "python -m pytest tests -q"}}],
            priority=6, urgency=4, impact=3, effort=3, risk=2,
            requires_approval=True, grant_action="optimize",
        )
        created.append(tid)
    return created


def enqueue_code_task(conn: sqlite3.Connection, goal: str, files: list[str],
                      steps: list[dict], tests: list[str] | None = None) -> int:
    backlog.ensure_schema(conn)
    return backlog.add(
        conn, goal, steps,
        priority=8, urgency=5, impact=4, effort=4, risk=3,
        requires_approval=True, grant_action="optimize",
        verify=True, verify_files=files, verify_tests=tests or [],
    )
