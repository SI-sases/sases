# core/services/agent_memory.py
# -*- coding: utf-8 -*-
"""A0: LLM 消息日志（append-only），与 UI 的 messages 双写。"""
import json
import re
from datetime import datetime

from ..db import db_cursor

_PROTOCOL_PREFIXES = ("[TASK]:", "[STEP_DONE]:", "[SUMMARY]:", "[TRACE]",
                      "[SUPERVISOR_PROGRESS]:", "[RED_PACKET]", "[MODIFY]")


def _next_seq(cur, conversation_id):
    cur.execute("SELECT COALESCE(MAX(seq),0)+1 FROM agent_messages WHERE conversation_id=?",
                (conversation_id,))
    row = cur.fetchone()
    return int(row[0] if not isinstance(row, dict) else row["COALESCE(MAX(seq),0)+1"])


def append_with_id(conversation_id, role, content, run_id=None, tool_calls=None, tool_call_id=None):
    if not conversation_id:
        return None
    with db_cursor(commit=True) as cur:
        seq = _next_seq(cur, conversation_id)
        cur.execute(
            "INSERT INTO agent_messages (conversation_id, run_id, seq, role, content, tool_calls, tool_call_id, created_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (int(conversation_id), run_id, seq, str(role or "user"), str(content or ""),
             json.dumps(tool_calls, ensure_ascii=False) if tool_calls else None,
             tool_call_id, datetime.utcnow().replace(microsecond=0).isoformat()),
        )
        return {"id": cur.lastrowid, "seq": seq}


def append(conversation_id, role, content, run_id=None, tool_calls=None, tool_call_id=None):
    if not conversation_id:
        return None
    with db_cursor(commit=True) as cur:
        seq = _next_seq(cur, conversation_id)
        cur.execute(
            "INSERT INTO agent_messages (conversation_id, run_id, seq, role, content, tool_calls, tool_call_id, created_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (int(conversation_id), run_id, seq, str(role or "user"), str(content or ""),
             json.dumps(tool_calls, ensure_ascii=False) if tool_calls else None,
             tool_call_id, datetime.utcnow().replace(microsecond=0).isoformat()),
        )
        return seq




def _repair_tool_pairs(messages):
    """Keep assistant tool_calls immediately followed by matching tool results."""
    out = []
    pending = []
    for msg in messages:
        role = msg.get("role")
        if pending:
            if role == "tool" and str(msg.get("tool_call_id")) in pending:
                pending.remove(str(msg.get("tool_call_id")))
                out.append(msg)
                continue
            for call_id in pending:
                out.append({"role": "tool", "tool_call_id": call_id,
                            "content": "[tool result unavailable]"})
            pending = []
        if role == "tool":
            continue
        out.append(msg)
        if role == "assistant" and msg.get("tool_calls"):
            pending = [str((c or {}).get("id")) for c in msg["tool_calls"] if (c or {}).get("id")]
    for call_id in pending:
        out.append({"role": "tool", "tool_call_id": call_id,
                    "content": "[tool result unavailable]"})
    return out

def _query_tokens(query):
    text = str(query or "").strip()
    if not text:
        return []
    out = []
    for part in re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z0-9_./-]{2,}", text):
        if re.search(r"[\u4e00-\u9fff]", part):
            out.extend(part[i:i+2] for i in range(max(0, len(part)-1)))
        else:
            out.append(part)
    seen = set()
    return [x for x in out if not (x in seen or seen.add(x))][:8]


def search(conversation_id, query, limit=4, before_id=None):
    tokens = _query_tokens(query)
    if not tokens:
        return []
    where = ["conversation_id=?", "COALESCE(compacted,0)=1"]
    args = [int(conversation_id)]
    if before_id:
        where.append("id < ?")
        args.append(int(before_id))
    where.append("(" + " OR ".join("content LIKE ? ESCAPE '\\'" for _ in tokens) + ")")
    args.extend(["%" + tok.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%" for tok in tokens])
    sql = ("SELECT id, role, substr(content,1,800) as content FROM agent_messages WHERE " +
           " AND ".join(where) + " ORDER BY id DESC LIMIT ?")
    args.append(max(1, min(int(limit), 20)))
    try:
        with db_cursor() as cur:
            rows = [dict(r) for r in cur.execute(sql, args).fetchall()]
        rows.reverse()
        return rows
    except Exception:
        return []


def _latest_user_text(conversation_id):
    try:
        with db_cursor() as cur:
            row = cur.execute(
                "SELECT id, content FROM agent_messages WHERE conversation_id=? AND role='user' "
                "AND COALESCE(compacted,0)=0 ORDER BY id DESC LIMIT 1", (int(conversation_id),),
            ).fetchone()
        return (int(row["id"]), str(row["content"] or "")) if row else (0, "")
    except Exception:
        return (0, "")


def _summary_record(conversation_id):
    with db_cursor() as cur:
        cur.execute("SELECT * FROM agent_summary WHERE conversation_id=?", (int(conversation_id),))
        row = cur.fetchone()
        if not row:
            return "", 0, ""
        d = dict(row)
        summary = d.get("summary") or ""
        summary_msg_id = d.get("summary_message_id")
        if summary_msg_id:
            cur.execute("SELECT content FROM agent_messages WHERE id=?", (int(summary_msg_id),))
            sr = cur.fetchone()
            if sr:
                summary = sr["content"] or summary
        return summary, int(d.get("covered_until_id") or 0), str(summary_msg_id or "")


def _is_admin_user(user_id):
    if not user_id:
        return False
    try:
        with db_cursor() as cur:
            row = cur.execute("SELECT is_admin FROM users WHERE id=?", (int(user_id),)).fetchone()
        return bool(row and int(row["is_admin"] or 0))
    except Exception:
        return False


def _task_state_block(conversation_id, run_id=None, user_id=None):
    parts = []
    try:
        from . import conversation_state
        checkpoint = conversation_state.get(conversation_id, run_id) or conversation_state.get(conversation_id, 0)
        rendered = conversation_state.render(checkpoint)
        if rendered:
            parts.append(rendered)
    except Exception:
        pass
    try:
        from . import todo_service
        todos = todo_service.get(conversation_id, run_id)
        if not todos and run_id:
            todos = todo_service.latest(conversation_id)
        plan = todo_service.format_items(todos)
        if plan:
            parts.append(plan)
    except Exception:
        pass
    if _is_admin_user(user_id):
        try:
            from . import ops_inspection_service
            block = ops_inspection_service.prompt_block()
            if block:
                parts.append(block)
        except Exception:
            pass
        try:
            from . import task_graph_service
            block = task_graph_service.render(conversation_id, run_id)
            if block:
                parts.append(block)
        except Exception:
            pass
    try:
        with db_cursor() as cur:
            cur.execute(
                "SELECT goal FROM agent_goals WHERE conversation_id=? AND status='active' "
                "ORDER BY id DESC LIMIT 5",
                (int(conversation_id),),
            )
            goals = [str(r["goal"]) for r in cur.fetchall() if r["goal"]]
        if goals:
            parts.append("【活跃目标】\n" + "\n".join("- " + g[:500] for g in goals))
    except Exception:
        pass
    try:
        latest_id, query = _latest_user_text(conversation_id)
        if query:
            hits = search(conversation_id, query, limit=3, before_id=latest_id or None)
            if hits:
                lines = ["【旧消息检索】"]
                for h in hits:
                    lines.append("#%s %s: %s" % (h.get("id"), h.get("role"), str(h.get("content") or "")[:500]))
                parts.append("\n".join(lines))
    except Exception:
        pass
    return "\n\n".join(parts)


def history(conversation_id, limit=400, run_id=None, user_id=None):
    summary, covered, summary_msg_id = _summary_record(conversation_id)
    state = _task_state_block(conversation_id, run_id, user_id)
    with db_cursor() as cur:
        if run_id:
            cur.execute(
                "SELECT role, content, tool_calls, tool_call_id FROM agent_messages "
                "WHERE conversation_id=? AND run_id=? AND COALESCE(compacted,0)=0 "
                "ORDER BY seq DESC LIMIT ?",
                (int(conversation_id), int(run_id), int(limit)),
            )
        elif summary_msg_id:
            cur.execute(
                "SELECT role, content, tool_calls, tool_call_id FROM agent_messages "
                "WHERE conversation_id=? AND COALESCE(compacted,0)=0 AND id<>? "
                "ORDER BY seq DESC LIMIT ?",
                (int(conversation_id), int(summary_msg_id), int(limit)),
            )
        else:
            cur.execute(
                "SELECT role, content, tool_calls, tool_call_id FROM agent_messages "
                "WHERE conversation_id=? AND id>? ORDER BY seq DESC LIMIT ?",
                (int(conversation_id), covered, int(limit)),
            )
        rows = [dict(r) for r in cur.fetchall()]
    rows.reverse()
    out = []
    if summary:
        out.append({"role": "assistant" if summary_msg_id else "user",
                    "content": summary if summary_msg_id else "【历史摘要】\n" + str(summary)})
    if state:
        out.append({"role": "user", "content": "【当前任务状态】\n" + state})
    for r in rows:
        m = {"role": r["role"], "content": r["content"] or ""}
        if r.get("tool_calls"):
            try:
                m["tool_calls"] = json.loads(r["tool_calls"])
            except Exception:
                pass
        if r.get("tool_call_id"):
            m["tool_call_id"] = r["tool_call_id"]
        out.append(m)
    return _repair_tool_pairs(out)


def replace_tool_result(conversation_id, tool_call_id, content):
    if not tool_call_id:
        return 0
    with db_cursor(commit=True) as cur:
        cur.execute(
            "UPDATE agent_messages SET content=? WHERE id=("
            "SELECT id FROM agent_messages WHERE conversation_id=? AND role='tool' AND tool_call_id=? "
            "ORDER BY id DESC LIMIT 1)",
            (str(content or ""), int(conversation_id), tool_call_id),
        )
        return cur.rowcount


def count(conversation_id):
    with db_cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM agent_messages WHERE conversation_id=?", (int(conversation_id),))
        r = cur.fetchone()
        return int(r[0] if not isinstance(r, dict) else list(r.values())[0])


def backfill(conversation_id):
    """Incrementally import UI messages missing from agent_messages."""
    if not conversation_id:
        return 0
    with db_cursor() as cur:
        cur.execute("SELECT sender, content FROM messages WHERE conversation_id=? ORDER BY id ASC",
                    (int(conversation_id),))
        rows = [dict(r) for r in cur.fetchall()]
        cur.execute("SELECT role, content FROM agent_messages WHERE conversation_id=?",
                    (int(conversation_id),))
        existing = {(str(r["role"]), str(r["content"] or "")) for r in cur.fetchall()}
    n = 0
    for r in rows:
        text = str(r.get("content") or "")
        if not text or any(text.startswith(p) for p in _PROTOCOL_PREFIXES):
            continue
        role = "user" if r.get("sender") == "user" else "assistant"
        key = (role, text)
        if key in existing:
            continue
        append(conversation_id, role, text)
        existing.add(key)
        n += 1
    return n
