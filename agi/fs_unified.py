"""Unified filesystem entry point: fs(action, scope)."""
from __future__ import annotations

from . import fs_tools, local_bridge

READ_ACTIONS = {"list", "read", "grep", "glob"}
WRITE_ACTIONS = {"write", "edit", "mkdir", "copy", "move", "delete"}


def run(args: dict) -> dict:
    action = str(args.get("action") or "list").lower()
    scope = str(args.get("scope") or "server").lower()
    if action not in READ_ACTIONS | WRITE_ACTIONS:
        return {"ok": False, "error": f"unknown fs action: {action}"}
    if action == "delete":
        from . import repair_grants
        blocked = repair_grants.gate(args.get("incident_id"), "delete")
        if blocked:
            return blocked
    if scope == "local":
        target = "fs." + action
        if action in READ_ACTIONS:
            return local_bridge.run_readonly(target, args)
        return local_bridge.start(target, {k: v for k, v in args.items() if k != "scope"})
    handler = {
        "list": fs_tools.list_dir, "read": fs_tools.read_file,
        "grep": fs_tools.grep, "glob": fs_tools.glob_files,
        "write": fs_tools.write_file, "edit": fs_tools.edit_file,
        "mkdir": fs_tools.mkdir, "copy": fs_tools.copy_path,
        "move": fs_tools.move_path, "delete": fs_tools.delete_path,
    }[action]
    payload = {k: v for k, v in args.items() if k != "scope"}
    return handler(payload)
