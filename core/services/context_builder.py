"""Token-budgeted context assembly over the existing agent_messages log."""
from __future__ import annotations

import os

from . import agent_context, agent_memory, memory_service, token_meter


def _budget():
    return token_meter.pressure_budget(
        model_window=int(os.getenv("SASES_CTX_WINDOW", "131072")),
        output_cap=int(os.getenv("SASES_CTX_OUTPUT", "4096")),
        headroom=int(os.getenv("SASES_CTX_HEADROOM", "32768")),
    )


def _recall_block(user_id, goal):
    if not user_id or not goal or os.getenv("SASES_CONTEXT_RECALL", "1") != "1":
        return ""
    try:
        rows = memory_service.recall(user_id=int(user_id), query=str(goal), top_k=3)
        lines = []
        for row in rows[:3]:
            text = str(row.get("content") or row.get("text") or "").strip()
            if text:
                lines.append("- " + text[:300])
        return "\n".join(lines)
    except Exception as exc:
        print("[context] recall failed: " + str(exc))
        return ""


def build(conversation_id, run_id=None, system_prompt="", limit=400,
          user_id=None, goal="", mode="strict"):
    """Return recent history trimmed to the token budget plus a runtime block."""
    messages = agent_memory.history(conversation_id, limit=limit, run_id=run_id, user_id=user_id)
    parts = []
    recall = _recall_block(user_id, goal)
    if recall:
        parts.append("【相关任务记忆】\n" + recall)
    try:
        preference = memory_service.prompt_for(int(user_id)) if user_id else ""
        if preference:
            parts.append(preference)
    except Exception as exc:
        print("[context] preference failed: " + str(exc))
    try:
        runtime = agent_context.build_runtime_context(user_id, conversation_id, goal, mode) if user_id else ""
        if runtime:
            parts.append(runtime)
    except Exception as exc:
        print("[context] runtime failed: " + str(exc))
    context_text = "\n\n".join(parts)[:2400]

    budget = _budget()
    available = max(1024, budget["threshold"] - token_meter.estimate_text(system_prompt)
                    - token_meter.estimate_text(context_text))
    used = token_meter.measure(messages)["messages"]
    trimmed = 0
    while len(messages) > 1 and used > available:
        messages.pop(0)
        trimmed += 1
        while messages and messages[0].get("role") == "tool":
            messages.pop(0)
            trimmed += 1
        used = token_meter.measure(messages)["messages"]
    return {
        "messages": messages,
        "context_text": context_text,
        "used_tokens": used,
        "available_tokens": available,
        "trimmed": trimmed,
        "summary_used": False,
    }
