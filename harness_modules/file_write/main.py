# harness_modules/file_write/main.py
"""file_write —— 直接写入文件内容（无长度限制）。

与 file_patch 的区别：
  - file_patch：支持片段替换、锚点插入、创建、覆写，参数多
  - file_write：只做"写入内容"，参数最少

用途：长文件（> 2000 字符）时使用。
"""
import os
from datetime import datetime

ALLOWED_DIRS = ("static/", "core/", "scripts/", "docs/", "harness_modules/", "data/", "logs/", "launcher/")
SELF_PROTECTED_FILES = {
    "harness_modules/file_write/main.py",
    "harness_modules/file_write/manifest.json",
}
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BACKUP_DIR = ".backups"


def _validate_path(file_path):
    if not file_path or not isinstance(file_path, str):
        raise ValueError("缺少 file_path")
    p = file_path.replace("\\", "/").strip()
    home = os.path.abspath(os.path.expanduser("~")).replace("\\", "/").rstrip("/").lower()
    absolute = bool(p.startswith("/") or (len(p) > 1 and p[1] == ":"))
    if absolute:
        if not p.lower().startswith(home + "/"):
            raise ValueError("只允许写入当前用户目录: " + p)
        low = p.lower()
        if any(x in low for x in (".ssh", "appdata", "windows", "program files", ".env", "users.db")):
            raise ValueError("禁止写入敏感路径: " + p)
        return p
    if ".." in p.split("/"):
        raise ValueError("禁止路径穿越: " + p)
    if not any(p.startswith(d) for d in ALLOWED_DIRS):
        raise ValueError("只允许写入: " + " / ".join(ALLOWED_DIRS) + "，收到: " + p)
    if p in SELF_PROTECTED_FILES:
        raise ValueError("禁止修改受保护文件: " + p)
    return p

def run(params):
    _content = params.get("content") or params.get("new_content") or params.get("text") or ""
    if not _content and not params.get("allow_empty"):
        return {"success": False, "error": "content 为空，拒绝写入空文件。如确需空文件请传 allow_empty=true"}
    if isinstance(_content, str) and _content.strip().startswith('{"success"') and '"file_path"' in _content:
        return {"success": False, "error": "content 看起来是 file_read 的 JSON 返回值，请先提取 data[\"content\"] 字段后再写入"}

    file_path = params.get("file_path", "")
    content = _content
    safe_path = _validate_path(file_path)
    abs_path = os.path.abspath(safe_path)

    # P1: 先读后写 / 版本校验（新建文件放行）
    if not os.path.isabs(safe_path):
        try:
            from core.services import fs_policy
            _ok_fs, _code_fs, _msg_fs = fs_policy.check_modify(params.get("_run_id"), safe_path)
            if not _ok_fs:
                return {"success": False, "code": _code_fs, "error": _msg_fs}
        except Exception as _e_fs:
            print("[file_write] fs_policy 失败: " + str(_e_fs))

    existed = os.path.exists(abs_path)
    old_length = 0
    backup_path = None

    if existed:
        try:
            old_length = os.path.getsize(abs_path)
            os.makedirs(BACKUP_DIR, exist_ok=True)
            safe_name = safe_path.replace("/", "__")
            ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            backup_path = os.path.join(BACKUP_DIR, f"{safe_name}.{ts}.bak")
            with open(abs_path, "r", encoding="utf-8") as src:
                with open(backup_path, "w", encoding="utf-8") as dst:
                    dst.write(src.read())
        except Exception as e:
            print(f"[file_write] backup failed: {e}")

    parent = os.path.dirname(abs_path)
    if parent:
        os.makedirs(parent, exist_ok=True)

    with open(abs_path, "w", encoding="utf-8") as f:
        f.write(content)

    result = {
        "success": True,
        "mode": "overwrite" if existed else "create",
        "file_path": safe_path,
        "old_length": old_length,
        "new_length": len(content),
        "backup": backup_path,
        "restart_required": (not os.path.isabs(safe_path)) and safe_path.startswith("core/"),
    }

    # 自动语法检查
    if safe_path.endswith(".py"):
        try:
            import ast
            ast.parse(content)
        except SyntaxError as e:
            result["success"] = False
            result["syntax_error"] = f"line {e.lineno}: {e.msg}"
            result["error"] = "SYNTAX_ERROR: " + result["syntax_error"]
    return result
