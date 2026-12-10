"""Execution adapters for the tool catalog.

Metadata and execution are deliberately separate:
- ToolCatalog answers "what can I call?"
- ToolExecutor answers "how is it executed?"
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class ToolExecutor(ABC):
    @abstractmethod
    def invoke(self, tool_id: str, args: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError


class LocalToolExecutor(ToolExecutor):
    """Execute through the agi ToolRegistry (profile/risk/approval intact)."""

    def __init__(self, registry, profile: str = "main") -> None:
        self.registry = registry
        self.profile = profile

    def invoke(self, tool_id: str, args: dict[str, Any]) -> dict[str, Any]:
        return self.registry.invoke(self.profile, tool_id, args)


class HarnessToolExecutor(ToolExecutor):
    """Execute a legacy harness module through the bridge.

    This is a low-level executor. Do not call it directly from a model without
    a ToolSpec risk/approval decision.
    """

    def invoke(self, tool_id: str, args: dict[str, Any]) -> dict[str, Any]:
        from agi.harness_bridge import invoke
        return invoke(tool_id, args)
