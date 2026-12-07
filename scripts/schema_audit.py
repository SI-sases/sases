#!/usr/bin/env python3
"""Read-only schema audit: required tables vs optional feature tables."""
from __future__ import annotations

import argparse
import json
import sqlite3

REQUIRED = (
    "users", "conversations", "messages", "agent_messages",
    "approvals", "agent_pending_tools", "supervisor_runs",
    "run_steps", "run_trace", "chat_events", "chat_turns", "chat_inbox",
    "feedback_inbox", "subagent_reports", "schema_version",
)

OPTIONAL = (
    "client_agent_events", "control_commands", "device_command_events",
    "device_commands", "device_grants", "device_transfer_messages",
    "interaction_steering", "push_subscriptions", "telemetry_events",
    "user_blocks", "user_devices", "source_credit_ledger",
    "source_credit_state", "voice_sessions", "hive_alerts",
    "cross_transfer_inbox",
)


def audit(path: str) -> dict:
    conn = sqlite3.connect(path)
    try:
        names = {row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        conn.close()
    return {
        "path": path,
        "tables": len(names),
        "missing_required": [x for x in REQUIRED if x not in names],
        "missing_optional": [x for x in OPTIONAL if x not in names],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="users.db")
    args = parser.parse_args()
    result = audit(args.db)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["missing_required"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
