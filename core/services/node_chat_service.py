"""Persist node-editor chat messages."""
from __future__ import annotations

import json
import time
from core.db import db_cursor
from core.services import node_graph_service


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS node_chat_messages(
            id INTEGER PRIMARY KEY AUTOINCREMENT, owner_sases_id TEXT NOT NULL,
            graph_uid TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL,
            attachments_json TEXT NOT NULL DEFAULT '[]', references_json TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL)""")
        try:
            cur.execute("ALTER TABLE node_chat_messages ADD COLUMN references_json TEXT NOT NULL DEFAULT '[]'")
        except Exception:
            pass


def add(owner_sases_id: str, graph_uid: str, role: str, content: str, attachments: list | None = None, references: list | None = None) -> dict:
    ensure_schema()
    if not node_graph_service.get_graph(owner_sases_id, graph_uid):
        raise KeyError("graph not found")
    from core.services import chat_envelope_service
    env = chat_envelope_service.normalize(role, content, attachments, references)
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO node_chat_messages(owner_sases_id,graph_uid,role,content,attachments_json,references_json,created_at) VALUES(?,?,?,?,?,?,?)",
                    (owner_sases_id, graph_uid, env["role"], env["content"],
                     json.dumps(env["attachments"], ensure_ascii=False)[:20000],
                     json.dumps(env["references"], ensure_ascii=False)[:20000], time.strftime("%Y-%m-%dT%H:%M:%S")))
        mid = cur.lastrowid
    return {"id": mid, "role": env["role"], "content": env["content"], "attachments": env["attachments"], "references": env["references"]}


def list_messages(owner_sases_id: str, graph_uid: str, limit: int = 100) -> list[dict]:
    ensure_schema()
    if not node_graph_service.get_graph(owner_sases_id, graph_uid):
        raise KeyError("graph not found")
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_chat_messages WHERE owner_sases_id=? AND graph_uid=? ORDER BY id ASC LIMIT ?",
                    (owner_sases_id, graph_uid, int(limit)))
        out = []
        for r in cur.fetchall():
            d = dict(r)
            try:
                d["attachments"] = json.loads(d.pop("attachments_json") or "[]")
            except Exception:
                d["attachments"] = []
            try:
                d["references"] = json.loads(d.pop("references_json") or "[]")
            except Exception:
                d["references"] = []
            out.append(d)
        return out
