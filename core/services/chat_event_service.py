"""Durable chat turn/event log (DSH-style separation foundation)."""
from __future__ import annotations

import json
import sqlite3

from ..db import db_cursor


def create_turn(conversation_id, user_id, request_id=None):
    with db_cursor(commit=True) as cur:
        if request_id:
            cur.execute("SELECT id FROM chat_turns WHERE conversation_id=? AND request_id=?",
                        (int(conversation_id), str(request_id)))
            row = cur.fetchone()
            if row:
                return int(row["id"])
        cur.execute("INSERT INTO chat_turns(conversation_id,user_id,status,request_id,started_at)"
                    " VALUES (?,?, 'running', ?, CURRENT_TIMESTAMP)",
                    (int(conversation_id), int(user_id), request_id))
        return cur.lastrowid


def append_event(conversation_id, turn_id, event_type, payload=None, source_key=None):
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT COALESCE(MAX(seq),0)+1 AS n FROM chat_events WHERE conversation_id=?",
                    (int(conversation_id),))
        seq = int(cur.fetchone()["n"])
        try:
            cur.execute("INSERT INTO chat_events(conversation_id,turn_id,seq,type,payload_json,source_key)"
                        " VALUES (?,?,?,?,?,?)",
                        (int(conversation_id), turn_id, seq, str(event_type),
                         json.dumps(payload or {}, ensure_ascii=False), source_key))
        except sqlite3.OperationalError:
            cur.execute("INSERT INTO chat_events(conversation_id,turn_id,seq,type,payload_json)"
                        " VALUES (?,?,?,?,?)",
                        (int(conversation_id), turn_id, seq, str(event_type),
                         json.dumps(payload or {}, ensure_ascii=False)))
        return {"seq": seq, "event_id": cur.lastrowid}


def list_events(conversation_id, after_seq=0, limit=500):
    with db_cursor() as cur:
        cur.execute("SELECT * FROM chat_events WHERE conversation_id=? AND seq>? ORDER BY seq LIMIT ?",
                    (int(conversation_id), int(after_seq), max(1, min(int(limit), 1000))))
        rows = []
        for r in cur.fetchall():
            d = dict(r)
            try:
                d["payload"] = json.loads(d.pop("payload_json") or "{}")
            except Exception:
                d["payload"] = {}
            rows.append(d)
        return rows


def finish_turn(turn_id, status="completed"):
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE chat_turns SET status=?, finished_at=CURRENT_TIMESTAMP WHERE id=?",
                    (str(status), int(turn_id)))
        return cur.rowcount > 0

def project_agent_message(conversation_id, row, turn_id=None):
    from .chat_projection import project
    written = []
    for i, (event_type, payload) in enumerate(project(row, turn_id=turn_id)):
        source_key = str(row.get("id") or "") + ":" + str(i)
        with db_cursor() as cur:
            cur.execute("SELECT 1 FROM chat_events WHERE conversation_id=? AND source_key=?",
                        (int(conversation_id), source_key))
            if cur.fetchone():
                continue
        written.append(append_event(conversation_id, turn_id, event_type, payload,
                                    source_key=source_key))
    return written

def recover_stale(max_age_minutes=30):
    """Mark abandoned chat turns/inbox claims after a restart."""
    with db_cursor(commit=True) as cur:
        cur.execute(
            "UPDATE chat_turns SET status='interrupted', finished_at=CURRENT_TIMESTAMP "
            "WHERE status='running' AND (started_at IS NULL OR "
            "started_at < datetime('now', ?))",
            ("-%d minutes" % int(max_age_minutes),))
        turns = cur.rowcount
        cur.execute(
            "UPDATE chat_inbox SET status='cancelled', claimed_at=CURRENT_TIMESTAMP "
            "WHERE status='claimed' AND (claimed_at IS NULL OR "
            "claimed_at < datetime('now', ?))",
            ("-%d minutes" % int(max_age_minutes),))
        inbox = cur.rowcount
    return {"turns": turns, "inbox": inbox}
