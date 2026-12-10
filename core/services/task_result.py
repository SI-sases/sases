"""Small, stable result contract shared by parent and child agents."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


ERROR_CODES = {
    "approval_required": "E_APPROVAL_REQUIRED",
    "permission": "E_PERMISSION",
    "not_found": "E_NOT_FOUND",
    "timeout": "E_TIMEOUT",
    "tool": "E_TOOL",
    "context": "E_CONTEXT",
    "model": "E_MODEL",
    "blocked": "E_BLOCKED",
    "cancelled": "E_CANCELLED",
}


def classify(status: str, error: str = "", summary: str = "") -> str:
    if status in ("completed", "done", "ok"):
        return ""
    text = (str(error or "") + " " + str(summary or "")).lower()
    if "approval" in text:
        return ERROR_CODES["approval_required"]
    if "permission" in text or "unauthorized" in text or "401" in text or "403" in text:
        return ERROR_CODES["permission"]
    if "not found" in text or "404" in text or "不存在" in text:
        return ERROR_CODES["not_found"]
    if "timeout" in text or "timed out" in text:
        return ERROR_CODES["timeout"]
    if "context" in text or "token" in text:
        return ERROR_CODES["context"]
    if "model" in text or "llm" in text:
        return ERROR_CODES["model"]
    if "tool" in text or "module" in text:
        return ERROR_CODES["tool"]
    if status in ("blocked",):
        return ERROR_CODES["blocked"]
    return "E_UNKNOWN"


def retryable(error_code: str) -> bool:
    return error_code in {
        ERROR_CODES["timeout"],
        ERROR_CODES["context"],
        ERROR_CODES["model"],
        ERROR_CODES["tool"],
        "E_UNKNOWN",
    }


@dataclass
class TaskResult:
    task_id: str
    parent_task_id: str = ""
    agent_id: str = ""
    status: str = "failed"
    error_code: str = ""
    retryable: bool = False
    attempts: int = 1
    step: int = 0
    tool: str = ""
    evidence: str = ""
    context_needed: list[str] = field(default_factory=list)
    suggested_action: str = ""
    artifacts: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)
