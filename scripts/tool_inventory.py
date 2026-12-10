"""Read-only tool inventory. Does not change tool behavior."""
from __future__ import annotations

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def agi_tools() -> list[str]:
    tree = ast.parse((ROOT / "agi" / "tools.py").read_text(encoding="utf-8"))
    names = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        if not (isinstance(fn, ast.Name) and fn.id == "ToolSpec"):
            continue
        if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            names.append(node.args[0].value)
    return sorted(set(names))


def harness_modules() -> list[str]:
    base = ROOT / "harness_modules"
    if not base.is_dir():
        return []
    return sorted(p.name for p in base.iterdir() if p.is_dir() and not p.name.startswith("_"))


def classify(name: str) -> str:
    if name.startswith(("browser.bilibili", "browser.douyin", "browser.youtube", "browser.reddit")):
        return "platform_specific"
    if name.startswith(("browser.", "screen_", "ui.")):
        return "ui_browser"
    if name.startswith(("fs", "file_", "dir_tree", "grep_code")):
        return "filesystem"
    if name.startswith(("http", "web_", "api_call")):
        return "http"
    if name.startswith("verify"):
        return "verify"
    if name.startswith(("subagent", "skill", "workflow", "mcp", "tool")):
        return "meta"
    return "other"


def main() -> None:
    agi = agi_tools()
    harness = harness_modules()
    print(json.dumps({
        "agi_tool_count": len(agi),
        "harness_module_count": len(harness),
        "agi_tools": [{"name": n, "family": classify(n)} for n in agi],
        "harness_modules": harness,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
