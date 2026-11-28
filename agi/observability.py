"""Stable hashes for agent observability (no execution decisions)."""
from __future__ import annotations

import hashlib
import json


def _hash(value) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def action_hash(tool: str, args: dict | None) -> str:
    return _hash({"tool": tool, "args": args or {}})


def state_hash(result: dict | None) -> str:
    result = result or {}
    return _hash({
        "url": result.get("url"),
        "title": result.get("title"),
        "text": str(result.get("text") or "")[-2000:],
        "elements": result.get("elements") or [],
    })


def progress_hash(step: int, result: dict | None) -> str:
    result = result or {}
    return _hash({
        "step": step,
        "path": result.get("path"),
        "url": result.get("url"),
        "ok": result.get("ok"),
        "bytes": result.get("bytes"),
    })
