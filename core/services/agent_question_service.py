# core/services/agent_question_service.py
# -*- coding: utf-8 -*-
"""ask_user v1/v2: model question -> card -> answer -> resume run."""
from datetime import datetime
import json

from ..db import db_cursor

MARKER = "[ASK_USER]:"


def _ensure_columns():
    with db_cursor(commit=True) as cur:
        cur.execute("PRAGMA table_info(agent_questions)")
        cols = {r[1] for r in cur.fetchall()}
        if "options_json" not in cols:
            cur.execute("ALTER TABLE agent_questions ADD COLUMN options_json TEXT")
        if "allow_input" not in cols:
            cur.execute("ALTER TABLE agent_questions ADD COLUMN allow_input INTEGER DEFAULT 1")
        if "multi_select" not in cols:
            cur.execute("ALTER TABLE agent_questions ADD COLUMN multi_select INTEGER DEFAULT 0")


def _decode_question(raw):
    """Return (display_text, question, options, allow_input, multi_select)."""
    text = str(raw or "")
    if MARKER not in text:
        return text, None, [], True, False
    idx = text.index(MARKER)
    q = text[idx + len(MARKER):].strip()
    clean = (text[:idx] + text[idx + len(MARKER):]).strip()
    options, allow_input, multi = [], True, False
    if q.startswith("{"):
        try:
            data = json.loads(q)
            if isinstance(data, dict):
                raw_options = data.get("options") if isinstance(data.get("options"), list) else []
                for o in raw_options:
                    if o is None:
                        continue
                    if isinstance(o, dict):
                        label = str(o.get("label") or o.get("value") or "")
                        value = str(o.get("value") if o.get("value") is not None else label)
                        options.append({"label": label, "value": value,
                                        "recommended": bool(o.get("recommended"))})
                    else:
                        options.append({"label": str(o), "value": str(o), "recommended": False})
                allow_input = bool(data.get("allow_input", True))
                multi = bool(data.get("multi_select", False))
                q = str(data.get("question") or "").strip()
        except Exception:
            pass
    return clean, q, options, allow_input, multi


def parse(content):
    """Backward-compatible: (clean_display_text, question_text)."""
    clean, q, _opts, _allow, _multi = _decode_question(content)
    return clean, q


def question_meta(content):
    """Structured marker metadata for broadcast/UI."""
    _clean, q, options, allow_input, multi = _decode_question(content)
    return {"question": q or "", "options": options,
            "allow_input": allow_input, "multi_select": multi}


def create(conversation_id, question, run_id=None, options=None,
           allow_input=True, multi_select=False):
    _ensure_columns()
    with db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO agent_questions "
            "(conversation_id, run_id, question, status, created_at, options_json, allow_input, multi_select) "
            "VALUES (?,?,?,'pending',?,?,?,?)",
            (int(conversation_id), run_id, str(question or "").strip(),
             datetime.now().isoformat(), json.dumps(options or [], ensure_ascii=False),
             1 if allow_input else 0, 1 if multi_select else 0),
        )
        return cur.lastrowid


def answer(question_id, answer_text):
    with db_cursor(commit=True) as cur:
        cur.execute(
            "UPDATE agent_questions SET status='answered', answer=?, answered_at=? WHERE id=?",
            (str(answer_text or ""), datetime.now().isoformat(), int(question_id)),
        )
        return cur.rowcount > 0


def get(question_id):
    with db_cursor() as cur:
        cur.execute("SELECT * FROM agent_questions WHERE id=?", (int(question_id),))
        row = cur.fetchone()
        return dict(row) if row else None


def pending(conversation_id):
    with db_cursor() as cur:
        cur.execute(
            "SELECT id, question, created_at, options_json, allow_input, multi_select "
            "FROM agent_questions WHERE conversation_id=? AND status='pending' "
            "ORDER BY id DESC LIMIT 5",
            (int(conversation_id),),
        )
        rows = []
        for r in cur.fetchall():
            d = dict(r)
            try:
                d["options"] = json.loads(d.pop("options_json") or "[]")
            except Exception:
                d["options"] = []
            rows.append(d)
        return rows
