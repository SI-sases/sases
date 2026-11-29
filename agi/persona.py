"""Optional persona layer for the operator chat.

The persona only rewrites presentation.  Facts come from state_view.
"""
from __future__ import annotations

import sqlite3
import time

MODES = ("work", "fish", "brief")


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS agi_persona_preferences ("
        "user_id INTEGER PRIMARY KEY, mode TEXT NOT NULL DEFAULT 'work', updated_at INTEGER)"
    )
    conn.commit()


def set_mode(conn: sqlite3.Connection, user_id: int, mode: str) -> str:
    ensure_schema(conn)
    mode = mode if mode in MODES else "work"
    conn.execute(
        "INSERT INTO agi_persona_preferences(user_id,mode,updated_at) VALUES(?,?,?) "
        "ON CONFLICT(user_id) DO UPDATE SET mode=excluded.mode,updated_at=excluded.updated_at",
        (user_id, mode, int(time.time())))
    conn.commit()
    return mode


def get_mode(conn: sqlite3.Connection, user_id: int) -> str:
    ensure_schema(conn)
    row = conn.execute("SELECT mode FROM agi_persona_preferences WHERE user_id=?",
                       (user_id,)).fetchone()
    return str(row[0]) if row else "work"


def render(state: dict, markdown: str, mode: str = "work") -> str:
    if mode == "brief":
        agents = state.get("agents") or {}
        incidents = state.get("incidents") or {}
        backlog = state.get("backlog") or {}
        return (f"agents={sum(agents.values())} "
                f"open_incidents={incidents.get('open', 0)} "
                f"backlog={sum(backlog.values())}")
    if mode != "fish":
        return markdown
    agents = state.get("agents") or {}
    incidents = state.get("incidents") or {}
    backlog = state.get("backlog") or {}
    active = agents.get("active", 0)
    open_inc = incidents.get("open", 0)
    prefix = (f"🐟 现在 {active} 条鱼在游，"
              f"{open_inc} 条卡鳃，"
              f"鱼食还剩 {sum(backlog.values())} 份。\n\n")
    return prefix + markdown


def ensure_conversation_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS agi_conversation_persona ("
        "conversation_id INTEGER PRIMARY KEY, mode TEXT NOT NULL DEFAULT 'work', updated_at INTEGER)"
    )
    conn.commit()


def set_conversation_mode(conn: sqlite3.Connection, conversation_id: int, mode: str) -> str:
    ensure_conversation_schema(conn)
    mode = mode if mode in MODES else "work"
    conn.execute(
        "INSERT INTO agi_conversation_persona(conversation_id,mode,updated_at) VALUES(?,?,?) "
        "ON CONFLICT(conversation_id) DO UPDATE SET mode=excluded.mode,updated_at=excluded.updated_at",
        (conversation_id, mode, int(time.time())))
    conn.commit()
    return mode


def get_conversation_mode(conn: sqlite3.Connection, conversation_id: int, user_id: int = 0) -> str:
    if conversation_id:
        ensure_conversation_schema(conn)
        row = conn.execute("SELECT mode FROM agi_conversation_persona WHERE conversation_id=?",
                           (conversation_id,)).fetchone()
        if row:
            return str(row[0])
    return get_mode(conn, user_id)
