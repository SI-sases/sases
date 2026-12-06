"""Token-budgeted context assembly over the existing agent_messages log."""
from __future__ import annotations

import os

from . import agent_memory, token_meter


def _budget():
    return token_meter.pressure_budget(
        model_window=int(os.getenv("SASES_CTX_WINDOW", "131072")),
        output_cap=int(os.getenv("SASES_CTX_OUTPUT", "4096")),
        headroom=int(os.getenv("SASES_CTX_HEADROOM", "32768")),
    )


def build(conversation_id, run_id=None, system_prompt="", limit=400):
    """Return recent history trimmed to the token budget.

    Keeps the newest messages. Never starts the retained window with a tool
    result whose assistant tool_call was trimmed.
    """
    messages = agent_memory.history(conversation_id, limit=limit, run_id=run_id)
    budget = _budget()
    system_tokens = token_meter.estimate_text(system_prompt)
    available = max(1024, budget["threshold"] - system_tokens)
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
        "used_tokens": used,
        "available_tokens": available,
        "trimmed": trimmed,
        "summary_used": False,
    }
