import os


def run(params):
    path = str((params or {}).get("path") or "").strip()
    line = int((params or {}).get("line") or 0)
    expected = str((params or {}).get("expected") or "")
    if not path or line < 1 or not expected:
        return {"success": False, "error": "path/line/expected required"}
    home = os.path.abspath(os.path.expanduser("~")).replace("\\", "/").rstrip("/").lower()
    p = os.path.abspath(path)
    low = p.replace("\\", "/").lower()
    if not (low.startswith(home + "/") or low.startswith(os.path.abspath(".").replace("\\", "/").lower() + "/")):
        return {"success": False, "error": "path not allowed"}
    try:
        with open(p, "r", encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()
    except Exception as exc:
        return {"success": False, "error": str(exc)}
    if line > len(lines):
        return {"success": False, "error": "line out of range"}
    actual = lines[line - 1].rstrip("\n\r")
    ok = expected in actual
    return {"success": ok, "path": p, "line": line, "actual": actual, "expected": expected,
            "evidence": {"type": "file_line", "path": p, "line": line, "value": actual}}
