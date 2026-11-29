"""Bounded retry policy for main/sub AGI recovery."""
from __future__ import annotations

import json
import sqlite3
import time

# (sub_retries, main_repairs, main_optimizations)
BUDGETS: dict[str, tuple[int, int, int]] = {
    "transient": (1, 0, 0),
    "timeout": (1, 1, 0),
    "selector": (1, 2, 0),
    "loop": (0, 1, 1),
    "context": (0, 1, 1),
    "tool_bug": (0, 1, 0),
    "quota": (0, 0, 0),
    "platform_limit": (0, 0, 0),
    "login": (0, 0, 0),
    "policy": (0, 0, 0),
    "local_offline": (0, 0, 0),
    "node_offline": (0, 0, 0),
    "unknown": (0, 1, 1),
}

HIGH_RISK = {"high", "critical"}
MAX_AUTO_ACTIONS = 4
AGENT_FAILURES = 3
AGENT_WINDOW = 600
GLOBAL_FAILURES = 20
GLOBAL_WINDOW = 300


def budget(failure_type: str) -> tuple[int, int, int]:
    return BUDGETS.get(failure_type, BUDGETS["unknown"])


def is_high_risk(incident: dict) -> bool:
    try:
        signal = json.loads(incident.get("signal_json") or "{}")
    except json.JSONDecodeError:
        signal = {}
    return str(signal.get("risk") or "").lower() in HIGH_RISK or bool(signal.get("external_write"))


def automatic_allowed(incident: dict) -> bool:
    failure = str(incident.get("failure_type") or "unknown")
    if failure in {"login", "policy", "quota", "platform_limit", "local_offline", "node_offline"}:
        return False
    if is_high_risk(incident):
        return False
    used = (int(incident.get("sub_attempts") or 0) + int(incident.get("main_attempts") or 0)
            + int(incident.get("optimize_attempts") or 0))
    return used < MAX_AUTO_ACTIONS


def agent_circuit_open(conn: sqlite3.Connection, agent_id: str) -> bool:
    now = int(time.time())
    try:
        recent = conn.execute(
            "SELECT COUNT(*) FROM agi_incidents WHERE agent_id=? AND created_at > ?",
            (agent_id, now - AGENT_WINDOW)).fetchone()[0]
        return int(recent) >= AGENT_FAILURES
    except sqlite3.OperationalError:
        return False


def circuit_open(conn: sqlite3.Connection) -> bool:
    now = int(time.time())
    try:
        recent = conn.execute(
            "SELECT COUNT(*) FROM agi_incidents WHERE created_at > ?", (now - GLOBAL_WINDOW,)).fetchone()[0]
        return int(recent) >= GLOBAL_FAILURES
    except sqlite3.OperationalError:
        return False
