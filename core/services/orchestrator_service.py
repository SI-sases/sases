"""Per-conversation orchestrator slot.

The "main AGI" is whichever configured agent the user selected for this
conversation, not a fixed __main_agi__ process.
"""
from __future__ import annotations

import time

from core.db import db_cursor

DEFAULT_AGENT = "__main_agi__"


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS orchestrator_sessions (
                conversation_id INTEGER PRIMARY KEY,
                selected_agent_id TEXT NOT NULL,
                profile_version INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            )
            """
        )


def get_session(conversation_id: int) -> dict:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute(
            "SELECT conversation_id,selected_agent_id,profile_version,updated_at "
            "FROM orchestrator_sessions WHERE conversation_id=?",
            (int(conversation_id),),
        )
        row = cur.fetchone()
    if not row:
        return {
            "conversation_id": int(conversation_id),
            "selected_agent_id": DEFAULT_AGENT,
            "profile_version": 0,
            "updated_at": "",
        }
    return dict(row)


def select_agent(conversation_id: int, selected_agent_id: str, profile_version: int = 0) -> dict:
    ensure_schema()
    agent_id = str(selected_agent_id or "").strip() or DEFAULT_AGENT
    with db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO orchestrator_sessions(conversation_id,selected_agent_id,profile_version,updated_at) "
            "VALUES(?,?,?,?) ON CONFLICT(conversation_id) DO UPDATE SET "
            "selected_agent_id=excluded.selected_agent_id, "
            "profile_version=excluded.profile_version, updated_at=excluded.updated_at",
            (int(conversation_id), agent_id, int(profile_version or 0),
             time.strftime("%Y-%m-%dT%H:%M:%S")),
        )
    return get_session(conversation_id)
