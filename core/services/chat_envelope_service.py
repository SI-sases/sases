"""Shared chat message envelope for chat and node editor."""
from __future__ import annotations

from typing import Any

ROLES = {"user", "assistant", "system"}


def _attachments(items: Any) -> list[dict]:
    out = []
    for a in (items or []):
        if not isinstance(a, dict):
            continue
        out.append({"file_id": str(a.get("file_id") or ""), "url": str(a.get("url") or ""),
                    "name": str(a.get("name") or "")[:300]})
    return out[:20]


def _references(items: Any) -> list[dict]:
    out = []
    for r in (items or []):
        if not isinstance(r, dict):
            continue
        out.append({"id": str(r.get("id") or ""), "type": str(r.get("type") or ""),
                    "title": str(r.get("title") or "")[:300],
                    "config": r.get("config") if isinstance(r.get("config"), dict) else {},
                    "result": str(r.get("result") or "")[:4000]})
    return out[:20]


def normalize(role: str = "user", content: str = "", attachments: Any = None,
              references: Any = None, agent_id: str = "") -> dict:
    role = role if role in ROLES else "user"
    return {"role": role, "content": str(content or "")[:20000],
            "attachments": _attachments(attachments), "references": _references(references),
            "agent_id": str(agent_id or "")[:100]}
