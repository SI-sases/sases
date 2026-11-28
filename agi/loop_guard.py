"""Cheap loop detection shared by local execution paths."""
from __future__ import annotations

import json


def check_steps(steps: list[dict], threshold: int = 2) -> dict | None:
    counts: dict[str, int] = {}
    for step in steps or []:
        tool = str((step or {}).get("tool") or "")
        args = (step or {}).get("args") or {}
        key = tool + ":" + json.dumps(args, ensure_ascii=False, sort_keys=True)
        counts[key] = counts.get(key, 0) + 1
        if counts[key] > threshold:
            return {"loop": True, "action_key": key, "count": counts[key],
                    "reason": "duplicate_action_suppressed"}
    return None
