import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))






ROLE_SPECS = {
    "log_analyst": {
        "prompt": "你是日志分析子代理。只读日志，找出错误、时间线、根因，输出简洁结论。",
        "tools": ["file_read", "grep_code", "dir_tree"],
    },
    "code_reviewer": {
        "prompt": "你是代码审查子代理。只读代码，指出风险、回归点、缺失测试，不修改文件。",
        "tools": ["file_read", "grep_code", "dir_tree"],
    },
    "frontend_checker": {
        "prompt": "你是前端检查子代理。只读前端文件，检查入口、样式、缓存、交互回归。",
        "tools": ["file_read", "grep_code", "dir_tree"],
    },
    "tester": {
        "prompt": "你是测试子代理。只读代码和测试，给出可执行测试建议与结果解读，不写文件。",
        "tools": ["file_read", "grep_code", "dir_tree"],
    },
}


def _role_spec(role):
    key = str(role or "").strip()
    spec = ROLE_SPECS.get(key)
    if not spec:
        return None
    try:
        from core.services import prompt_registry
        active = prompt_registry.active_or_canary(key)
        if active and active.get("content"):
            spec = dict(spec)
            spec["prompt"] = active["content"]
    except Exception:
        pass
    return spec


def _format_context(refs):
    """Build a bounded child prompt context from file/text refs."""
    import os
    out = []
    for ref in (refs or [])[:8]:
        if not isinstance(ref, dict):
            continue
        typ = str(ref.get("type") or "")
        if typ == "text":
            out.append(str(ref.get("content") or "")[:20000])
            continue
        if typ == "file":
            path = os.path.abspath(str(ref.get("path") or ""))
            low = path.lower()
            if not path or any(x in low for x in (".env", "users.db", "secret_key", "api_key")) or low.endswith((".key", ".pem", ".db")):
                out.append("[file skipped: " + path + "]")
                continue
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as fh:
                    lines = fh.readlines()
                spec = str(ref.get("lines") or "").strip()
                if spec and "-" in spec:
                    a, b = spec.split("-", 1)
                    start, end = int(a), int(b)
                    selected = lines[max(0, start - 1):max(0, end)]
                else:
                    selected = lines
                text = "".join(selected)
                limit = min(int(ref.get("max_bytes") or 200000), 2000000)
                out.append("FILE " + path + "\n" + text[:limit])
            except Exception as exc:
                out.append("[file error: " + path + ": " + str(exc) + "]")
    return "\n\n".join(out)[:400000]




def _parse_structured(content, schema):
    """Best-effort JSON extraction when a result schema is requested."""
    if not isinstance(schema, dict) or not schema:
        return None
    import json, re
    text = str(content or "").strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except Exception:
        return None




def _validate_schema(data, schema):
    """Validate top-level schema type hints; returns a list of errors."""
    if not isinstance(data, dict) or not isinstance(schema, dict):
        return []
    mapping = {"string": str, "array": list, "object": dict, "number": (int, float),
               "integer": int, "boolean": bool}
    errors = []
    for key, typ in schema.items():
        if key not in data:
            errors.append("missing:" + str(key))
            continue
        expected = mapping.get(str(typ).lower())
        if expected and not isinstance(data[key], expected):
            errors.append("type:" + str(key) + " expected " + str(typ))
    return errors


def run(params):
    goal = str((params or {}).get("goal") or "").strip()
    if not goal:
        return {"success": False, "error": "goal 不能为空"}
    _role = _role_spec((params or {}).get("role"))
    if _role:
        goal = _role["prompt"] + "\n\n" + goal
    _ctx = _format_context((params or {}).get("context_refs") or [])
    if _ctx:
        goal = goal + "\n\n[CONTEXT]\n" + _ctx
    from core.services.run_context import get_current
    from core.services.capacity_service import acquire_subagent_slot, release_subagent_slot
    ctx = get_current()
    agent_id = str((params or {}).get("agent_id") or "").strip() or str(ctx.get("subagent_agent_id") or "").strip() or None
    if not ctx.get("user_id") or not ctx.get("conversation_id"):
        return {"success": False, "error": "缺少父 run 上下文"}
    if not acquire_subagent_slot(30):
        return {"success": False, "error": "子智能体并发已满，请稍后继续"}
    try:
        from core.db import db_cursor
        from core.services import agent_loop
        with db_cursor(commit=True) as cur:
            cur.execute("INSERT INTO conversations (user_id,title,hidden,is_subagent) VALUES (?,?,1,1)",
                        (ctx["user_id"], "子任务"))
            cid = cur.lastrowid
            parent_id = ctx.get("run_id")
            _depth = 0
            _root_id = parent_id
            if parent_id:
                cur.execute("SELECT root_run_id,depth FROM supervisor_runs WHERE id=?", (parent_id,))
                _p = cur.fetchone()
                if _p:
                    _depth = int(_p["depth"] or 0) + 1
                    _root_id = _p["root_run_id"] or parent_id
            if _depth > 3:
                return {"success": False, "error": "子代理深度超过 3"}
            cur.execute("INSERT INTO supervisor_runs (user_id,conversation_id,supervisor_id,goal,status,"
                        "current_round,max_rounds,history,task_type,parent_run_id,root_run_id,role,depth) "
                        "VALUES (?,?,?,?,'running',0,1,'[]','subagent',?,?, 'child', ?)",
                        (ctx["user_id"], cid, "sases_assistant", goal, parent_id, _root_id, _depth))
            rid = cur.lastrowid
            cur.execute("INSERT INTO messages (conversation_id, sender, content, msg_type) VALUES (?, 'user', ?, 'standard')",
                        (cid, goal))
        loop = asyncio.run(agent_loop.run(
            ctx["user_id"], cid, goal, max_steps=min(int((params or {}).get("max_steps") or 4), 6),
            run_id=rid, mode="fast",
            allowed_tool_ids=[x for x in ((params or {}).get("tools") or ((_role or {}).get("tools") if _role else ["file_read", "grep_code", "dir_tree"])) if x in ("file_read", "grep_code", "dir_tree")],
            agent_id=agent_id,
        ))
        with db_cursor(commit=True) as cur:
            import json as _json_res
            _content_res = str(loop.get("content") or "").strip()
            cur.execute("UPDATE supervisor_runs SET status=?, finished_at=datetime('now'), result=? WHERE id=?",
                        ("completed" if loop.get("status") == "ok" else "failed",
                         _json_res.dumps({"status": loop.get("status"), "summary": _content_res[:8000],
                                          "schema": (params or {}).get("result_schema"),
                                          "structured": _parse_structured(_content_res, (params or {}).get("result_schema")),
                                          "schema_errors": _validate_schema(_parse_structured(_content_res, (params or {}).get("result_schema")),
                                                                           (params or {}).get("result_schema"))}, ensure_ascii=False),
                         rid))
            _content = str(loop.get("content") or "").strip()
            if _content:
                cur.execute("INSERT INTO messages (conversation_id, sender, content, msg_type) VALUES (?, 'assistant', ?, 'standard')",
                            (cid, _content[:8000]))
                try:
                    import os as _os_art
                    _dir = _os_art.path.join("data", "subagent")
                    _os_art.makedirs(_dir, exist_ok=True)
                    _path = _os_art.path.join(_dir, str(rid) + ".md")
                    with open(_path, "w", encoding="utf-8") as _fh:
                        _fh.write(_content[:200000])
                    cur.execute("INSERT INTO agent_artifacts(run_id,kind,path,content) VALUES (?,?,?,?)",
                                (rid, "report", _path, _content[:200000]))
                except Exception:
                    pass
        if _role and _role.get("_prompt_id"):
            try:
                from core.services import prompt_registry as _pr
                _pr.record_result(_role["_prompt_id"], loop.get("status") == "ok")
            except Exception:
                pass
        return {"success": loop.get("status") == "ok",
                "run_id": rid, "child_conversation_id": cid,
                "result": str(loop.get("content") or "")[:4000],
                "result_schema": (params or {}).get("result_schema")}
    except Exception as e:
        return {"success": False, "error": str(e)}
    finally:
        release_subagent_slot()
