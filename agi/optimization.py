"""Turn optimizer findings into approval-gated backlog tasks."""
from __future__ import annotations

import sqlite3

from . import backlog, optimizer


def enqueue(conn: sqlite3.Connection, limit: int = 3) -> list[int]:
    backlog.ensure_schema(conn)
    result = optimizer.analyze(conn)
    created = []
    for item in (result.get("suggestions") or [])[:limit]:
        if item.get("failure_type") == "selector":
            tid = propose_known_code_task(conn, "selector")
            if tid:
                created.append(tid)
            continue
        goal = f"优化: {item.get('failure_type')}: {item.get('suggestion')}"
        row = conn.execute(
            "SELECT id FROM agi_backlog WHERE goal=? AND created_at>=? LIMIT 1",
            (goal, int(__import__("time").time()) - 86400)).fetchone()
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


TEST_BY_FILE = {
    "agi/repair.py": ["tests/test_agi_incidents.py"],
    "agi/operator.py": ["tests/test_agi_operator.py", "tests/test_agi_intent.py"],
    "agi/verify.py": ["tests/test_agi_verify.py"],
    "agi/scheduler.py": ["tests/test_agi_scheduler.py"],
    "agi/backlog.py": ["tests/test_agi_scheduler.py"],
    "agi/persona.py": ["tests/test_agi_persona.py"],
    "agi/optimization.py": ["tests/test_agi_optimization.py"],
}


def tests_for_files(files: list[str]) -> list[str]:
    out = []
    for path in files:
        for test in TEST_BY_FILE.get(path, []):
            if test not in out:
                out.append(test)
    return out


def enqueue_code_task(conn: sqlite3.Connection, goal: str, files: list[str],
                      steps: list[dict], tests: list[str] | None = None,
                      health: str = "http://127.0.0.1:8001/health") -> int:
    backlog.ensure_schema(conn)
    return backlog.add(
        conn, goal, steps,
        priority=8, urgency=5, impact=4, effort=4, risk=3,
        requires_approval=True, grant_action="optimize",
        verify=True, verify_files=files, verify_tests=tests or tests_for_files(files),
        verify_health=health,
    )


SELECTOR_OLD = """    for element in elements:
        text = str(element.get("text") or "").lower()
        name = str(element.get("name") or "").lower()
        if wanted and wanted in (text, name):
            candidate = element
            break
"""

SELECTOR_NEW = """    for element in elements:
        text = str(element.get("text") or "").lower()
        name = str(element.get("name") or "").lower()
        if wanted and (wanted in text or text in wanted or wanted in name or name in wanted):
            candidate = element
            break
"""


def propose_known_code_task(conn: sqlite3.Connection, failure_type: str) -> int | None:
    if failure_type != "selector":
        return None
    return enqueue_code_task(
        conn,
        "优化代码: selector fallback partial match",
        ["agi/repair.py"],
        [
            {"tool": "fs.read", "args": {"path": "agi/repair.py", "scope": "server"}},
            {"tool": "fs.edit", "args": {"path": "agi/repair.py", "old": SELECTOR_OLD,
                                        "new": SELECTOR_NEW, "scope": "server"}},
        ],
        ["tests/test_agi_incidents.py"],
    )
