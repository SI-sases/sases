"""Map canonical agent_messages rows to UI chat_events.

Pure mapping only: no DB writes, no UI side effects.
"""
from __future__ import annotations

import json


def _tool_calls(value):
    if not value:
        return []
    if isinstance(value, list):
        return value
    try:
        data = json.loads(value)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def project(row, turn_id=None):
    """Return a list of (event_type, payload) for one agent_messages row."""
    role = str(row.get("role") or "")
    content = str(row.get("content") or "")
    base = {"turn_id": turn_id, "agent_message_id": row.get("id")}
    if role == "user":
        return [("user", {**base, "content": content})]
    if role == "tool":
        return [("tool_result", {**base, "content": content,
                                 "tool_call_id": row.get("tool_call_id")})]
    calls = _tool_calls(row.get("tool_calls"))
    if role == "assistant" and calls:
        out = []
        for call in calls:
            fn = call.get("function") or {}
            out.append(("tool_call", {**base, "tool_call_id": call.get("id"),
                                      "name": fn.get("name"),
                                      "arguments": fn.get("arguments")}))
        return out
    if role == "assistant" and content:
        return [("assistant_final", {**base, "content": content})]
    return []
