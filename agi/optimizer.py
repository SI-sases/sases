"""Failure-pattern analysis for the main AGI optimizer."""
from __future__ import annotations

import sqlite3
from collections import Counter

from . import incidents


def analyze(conn: sqlite3.Connection, limit: int = 20) -> dict:
    incidents.ensure_schema(conn)
    rows = conn.execute(
        "SELECT failure_type,error FROM agi_incidents ORDER BY id DESC LIMIT ?",
        (max(1, min(limit, 200)),),
    ).fetchall()
    counts = Counter(str(r[0] or "unknown") for r in rows)
    suggestions = []
    for failure_type, count in counts.most_common(5):
        if failure_type == "selector":
            suggestions.append({"failure_type": failure_type, "count": count,
                                "suggestion": "add role/name fallback and re-snapshot after failure"})
        elif failure_type in {"transient", "timeout"}:
            suggestions.append({"failure_type": failure_type, "count": count,
                                "suggestion": "retry with bounded backoff and a longer timeout"})
        elif failure_type in {"quota", "platform_limit"}:
            suggestions.append({"failure_type": failure_type, "count": count,
                                "suggestion": "fallback platform or wait until quota reset"})
        elif failure_type == "loop":
            suggestions.append({"failure_type": failure_type, "count": count,
                                "suggestion": "cancel, change strategy and avoid identical requeue"})
        elif failure_type == "login":
            suggestions.append({"failure_type": failure_type, "count": count,
                                "suggestion": "do not retry; escalate for human re-login"})
    return {"ok": True, "sample": len(rows), "counts": dict(counts),
            "suggestions": suggestions}
