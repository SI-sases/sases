"""Read-only tool catalog over the existing registry and harness modules."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ToolDescriptor:
    name: str
    source: str
    risk: str = "unknown"
    description: str = ""
    input_schema: dict[str, Any] = field(default_factory=dict)
    approval_required: bool = False
    profiles: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


CORE_NAMES = {
    "fs", "fs.read", "fs.list", "fs.grep",
    "http.download", "document.read",
    "ui.capture", "ui.click", "ui.type",
    "verify.run", "tool.search", "tool.describe",
    "subagent.spawn", "subagent.wait", "subagent.retry",
}


class ToolCatalog:
    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root or Path(__file__).resolve().parents[2])
        self._items: dict[str, ToolDescriptor] = {}

    def load(self) -> "ToolCatalog":
        self._items.clear()
        self._load_agi()
        self._load_harness()
        return self

    @classmethod
    def from_registry(cls, registry, root: Path | None = None) -> "ToolCatalog":
        catalog = cls(root)
        catalog._items.clear()
        catalog._load_registry(registry)
        catalog._load_harness()
        return catalog

    def _load_registry(self, registry) -> None:
        for spec in registry._tools.values():
            if spec.hidden:
                continue
            self._items[spec.id] = ToolDescriptor(
                name=spec.id, source="agi", risk=spec.risk,
                description=spec.description, input_schema=spec.input_schema or {},
                approval_required=spec.approval_required,
                profiles=sorted(spec.profiles),
            )

    def _load_agi(self) -> None:
        try:
            from agi.tools import build_default_registry
            registry = build_default_registry()
        except Exception:
            return
        self._load_registry(registry)

    def _load_harness(self) -> None:
        base = self.root / "harness_modules"
        if not base.is_dir():
            return
        for path in sorted(base.iterdir()):
            if not path.is_dir() or path.name.startswith("_"):
                continue
            name = path.name
            self._items.setdefault(name, ToolDescriptor(
                name=name, source="harness",
                description=f"Legacy harness module: {name}",
            ))

    def list(self, source: str = "", limit: int = 200) -> list[ToolDescriptor]:
        items = [v for v in self._items.values() if not source or v.source == source]
        return items[:max(1, min(int(limit), 500))]

    def search(self, query: str, source: str = "", limit: int = 10) -> list[ToolDescriptor]:
        q = str(query or "").strip().lower()
        items = [v for v in self._items.values()
                 if (not source or v.source == source)
                 and (not q or q in (v.name + " " + v.description).lower())]
        return items[:max(1, min(int(limit), 50))]

    def describe(self, name: str) -> ToolDescriptor | None:
        return self._items.get(str(name or "").strip())

    def core(self, limit: int = 50) -> list[ToolDescriptor]:
        return [v for v in self._items.values() if v.name in CORE_NAMES][:max(1, min(int(limit), 100))]

    def lazy(self, limit: int = 200) -> list[ToolDescriptor]:
        return [v for v in self._items.values() if v.name not in CORE_NAMES][:max(1, min(int(limit), 500))]
