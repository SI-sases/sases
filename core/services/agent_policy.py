# core/services/agent_policy.py
# -*- coding: utf-8 -*-
"""A1: agent loop 的策略钩子（审批/检查点/轨迹）。"""
WRITE_TOOLS = {"file_write", "smart_edit", "file_replace_range", "delete_block",
               "split_block", "git_ops"}
NETWORK_TOOLS = {"web_fetch", "api_call", "http_download", "http_async", "ssh_exec"}
_HIGH_RISK_TOOLS = {"delete_block", "split_block", "git_ops", "ssh_exec"}


def _is_high_risk(tool, args):
    import os
    if tool in _HIGH_RISK_TOOLS:
        return True
    if tool == "run_python":
        code = str((args or {}).get("code") or "")
        return any(x in code for x in ("os.remove", "shutil.rmtree", "rm -rf",
                                       "unlink(", "DROP TABLE", "DELETE FROM"))
    if tool not in WRITE_TOOLS or not isinstance(args, dict):
        return False
    fp = str(args.get("file_path") or "")
    if not fp:
        return True
    root = os.path.realpath(os.getcwd())
    real = os.path.realpath(fp)
    try:
        rel = os.path.relpath(real, root).replace("\\", "/")
    except Exception:
        return True
    if rel.startswith("..") or os.path.isabs(rel):
        return True
    if any(rel == x or rel.startswith(x + "/") for x in
           ("core", "scripts", "launcher", "build_portable", ".git")):
        return True
    if rel in ("app_full.py", "requirements.txt", "users.db", ".env") or "secret" in rel.lower():
        return True
    return False






def _safe_write_path(fp):
    import os
    fp = str(fp or "").strip()
    if not fp:
        return False
    root = os.path.realpath(os.getcwd())
    real = os.path.realpath(fp)
    try:
        rel = os.path.relpath(real, root).replace("\\", "/")
    except Exception:
        return False
    if rel.startswith("..") or os.path.isabs(rel):
        return False
    if any(rel == x or rel.startswith(x + "/") for x in
           ("core", "scripts", "launcher", "build_portable", ".git")):
        return False
    if rel in ("app_full.py", "requirements.txt", "users.db", ".env") or "secret" in rel.lower():
        return False
    return True


def _is_note_path(fp):
    import os
    rel = str(fp or "").replace("\\", "/").lstrip("./").lower()
    parts = rel.split("/")
    if any(x in parts for x in ("notes", "note", "memo", "memos", "笔记", "备忘")):
        return True
    base = parts[-1] if parts else ""
    return ("note" in base or "memo" in base or "笔记" in base or "备忘" in base) and base.endswith((".md", ".txt", ".json"))


def _is_main_agi_run(run_id):
    from ..db import db_cursor
    with db_cursor() as cur:
        cur.execute("SELECT supervisor_id, role FROM supervisor_runs WHERE id=?", (int(run_id),))
        row = cur.fetchone()
    if not row:
        return False
    sup = str(row["supervisor_id"] if isinstance(row, dict) else row[0] or "").lower()
    role = str(row["role"] if isinstance(row, dict) else row[1] or "").lower()
    return sup in ("__main_agi__", "main_agi") or role in ("main", "main_agi")


def _safe_wait_python(code: str) -> bool:
    """Allow only trivial waits/prints, never files/network/subprocess."""
    for raw in str(code or "").splitlines():
        line = raw.strip()
        if not line or line in ("pass", "import time"):
            continue
        if line.startswith("time.sleep(") or line.startswith("print("):
            continue
        return False
    return bool(str(code or "").strip())


def _auto_approved(run_id, tool, args):
    if tool == "run_python" and isinstance(args, dict):
        return _safe_wait_python(str(args.get("code") or ""))
    if tool not in ("file_write", "smart_edit", "file_replace_range") or not isinstance(args, dict):
        return False
    fp = str((args or {}).get("file_path") or "")
    if not _safe_write_path(fp):
        return False
    if _is_note_path(fp):
        return True
    return bool(run_id) and _is_main_agi_run(run_id)
class ApprovalRequired(Exception):
    def __init__(self, step, tool):
        self.step = step
        self.tool = tool
        super().__init__("awaiting approval: " + str(tool))


async def before_tool(user_id, conversation_id, run_id, step, tool, args):
    import os
    try:
        from . import tool_policy
        _need = bool(run_id) and tool_policy.requires_approval(tool, args)
        if run_id and _need:
            from . import approval_service
            if not approval_service.is_approved(run_id, str(step), {"step": step, "module_id": tool}):
                if _auto_approved(run_id, tool, args):
                    approval_service.decide(run_id, str(step), "allow", "once")
                    print("[policy] auto-approved " + str(tool) + " run=" + str(run_id))
                else:
                    await approval_service.request_approval(run_id, str(step),
                                                            {"step": step, "module_id": tool},
                                                            conversation_id, user_id)
                    raise ApprovalRequired(step, tool)
    except ApprovalRequired:
        raise
    except Exception as e:
        print("[policy] approval 检查失败: " + str(e))
    try:
        if run_id and tool in WRITE_TOOLS and isinstance(args, dict):
            fp = args.get("file_path")
            if fp:
                from . import checkpoint_service
                checkpoint_service.snapshot(run_id, str(step), fp)
    except Exception as e:
        print("[policy] checkpoint 失败: " + str(e))
    try:
        if run_id:
            from . import trace_service
            trace_service.emit(run_id, conversation_id, 2, "tool_start",
                               content="调用 " + str(tool), tool=str(tool), status="running")
    except Exception:
        pass


async def after_tool(user_id, conversation_id, run_id, step, tool, args, ok, text):
    try:
        if run_id:
            from . import trace_service
            trace_service.emit(run_id, conversation_id, 2, "tool_done",
                               content=str(text)[:500], tool=str(tool),
                               status="success" if ok else "failed")
    except Exception:
        pass
