"""Chat turn runner + durable queue drain."""
from __future__ import annotations

import asyncio
import json

from ..db import db_cursor
from . import chat_event_service

_TASKS = set()


def _spawn(coro):
    task = asyncio.create_task(coro)
    _TASKS.add(task)
    task.add_done_callback(_TASKS.discard)
    return task


def start_turn(conversation_id, user_id, agent_id, content, sender_agent_id=None,
               msg_type="standard", permissions=None, request_id=None):
    turn_id = chat_event_service.create_turn(conversation_id, user_id, request_id=request_id)
    chat_event_service.append_event(conversation_id, turn_id, "user", {"content": content})
    _spawn(_run_turn(conversation_id, user_id, agent_id, turn_id, content,
                     sender_agent_id, msg_type, permissions))
    return turn_id


async def _run_turn(conversation_id, user_id, agent_id, turn_id, content,
                    sender_agent_id, msg_type, permissions):
    from .message.send import send_message
    try:
        res = await asyncio.wait_for(send_message(
            user_id=int(user_id), conversation_id=int(conversation_id),
            agent_id=agent_id, content=content, sender_agent_id=sender_agent_id,
            msg_type=msg_type or "standard", permissions=permissions, agent_mode="strict"),
            timeout=180)
        chat_event_service.append_event(conversation_id, turn_id, "final",
                                        {"reply": (res or {}).get("assistant_reply")})
        chat_event_service.finish_turn(turn_id, "completed")
    except asyncio.TimeoutError:
        chat_event_service.append_event(conversation_id, turn_id, "error",
                                        {"error": "执行超时（180 秒），请重试"})
        chat_event_service.finish_turn(turn_id, "failed")
    except Exception as exc:
        chat_event_service.append_event(conversation_id, turn_id, "error", {"error": str(exc)})
        chat_event_service.finish_turn(turn_id, "failed")
    finally:
        await drain(conversation_id, user_id, agent_id)


async def drain(conversation_id, user_id, agent_id):
    """Claim and run the next queued inbox row for this conversation."""
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT id,content,sender_agent_id,msg_type,permissions_json,request_id"
                    " FROM chat_inbox WHERE conversation_id=? AND status='queued'"
                    " ORDER BY id LIMIT 1", (int(conversation_id),))
        row = cur.fetchone()
        if not row:
            return
        row = dict(row)
        try:
            row["permissions"] = json.loads(row.get("permissions_json") or "{}")
        except Exception:
            row["permissions"] = {}
        cur.execute("UPDATE chat_inbox SET status='claimed', claimed_at=CURRENT_TIMESTAMP WHERE id=?",
                    (row["id"],))
    turn_id = chat_event_service.create_turn(conversation_id, user_id, request_id=row.get("request_id"))
    chat_event_service.append_event(conversation_id, turn_id, "user", {"content": row["content"]})
    _spawn(_run_turn(conversation_id, user_id, agent_id, turn_id, row["content"],
                     row.get("sender_agent_id"), row.get("msg_type") or "standard",
                     row.get("permissions")))
