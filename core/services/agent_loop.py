# core/services/agent_loop.py
# -*- coding: utf-8 -*-
"""A1: append-only agent loop（flag 控制，默认仍走 fast_agent 旧路径）。"""
import asyncio
import json
import os
import shutil

from core import tool_gateway
from core.services import agent_memory
from core.services import token_meter, tool_pruner
from core.services import todo_service
from core.services import run_control_service
from core.services.agent_policy import before_tool, after_tool, WRITE_TOOLS, ApprovalRequired
from core.services.swarm.llm_parser import client, MODEL
from core.services.swarm.prompts import BASE_SYSTEM, BASE_PREFIX_HASH


def _record_main_failure(run_id, conversation_id, user_id, agent_id, error):
    """Record a failure of the root/main run, not just child runs.

    A main model failure has no child to report upwards.  Persist an incident
    against the main run so the execution center and any supervisor can see it,
    and return a stable user-facing summary instead of a raw provider error.
    """
    import re
    from .task_result import classify, retryable
    from . import incident_service
    text = str(error or "")
    code = classify("failed", text)
    clean = re.sub(r"(?i)(api[_ -]?key|authorization|bearer)[^,;\s]*", r"\1=***", text)[:800]
    try:
        incident_service.record_attempt(
            task_id=str(run_id or ""), path="main_model", tool="llm",
            status="failed", error_code=code, evidence=clean,
            next_action="switch_model_or_retry",
        )
        incident_service.record(
            parent_run_id=str(run_id or ""),
            child_run_id="",
            agent_id=str(agent_id or "main"),
            status="failed",
            error_code=code,
            retryable=retryable(code),
            attempts=1,
            evidence=clean,
            suggested_action="switch_model_or_check_api_key",
        )
    except Exception as exc:
        print("[incident] main failure record failed: " + str(exc))
    return ("执行失败：模型调用未成功（" + code + "）。"
            "已记录主任务 incident，请切换可用模型或检查 API Key；"
            "原始错误：" + clean)


def _direct_syntax_error(path):
    """独立于 verify_syntax 的语法回读校验（Python compile + tree-sitter JS）。"""
    try:
        from .syntax_service import check
        r = check(path)
        if r.get("ok"):
            return None
        return str(r.get("error") or "syntax error")
    except Exception as e:
        return "syntax checker unavailable: " + str(e)



def _needs_plan(goal, mode):
    if mode != "strict":
        return False
    text = str(goal or "")
    if len(text) >= 120:
        return True
    markers = ("然后", "之后", "最后", "同时", "步骤", "汇总", "批量",
               "依次", "再读回", "写入后", "修复并", "并且")
    return any(m in text for m in markers)


READ_PARALLEL_TOOLS = {"file_read", "grep_code", "dir_tree", "web_fetch",
                       "read_user_doc", "search_tools"}


def _is_investigation(goal):
    text = str(goal or "")
    markers = ("看看", "看下", "看一下", "是什么", "为什么", "问题", "检查",
               "分析", "怎么样", "是否", "排查", "诊断")
    write = ("改", "修复", "创建", "写入", "删除", "重命名", "重构",
             "实现", "添加", "部署", "安装")
    return any(m in text for m in markers) and not any(w in text for w in write)


def _is_write_task(goal):
    text = str(goal or "")
    return any(w in text for w in ("改", "修复", "创建", "写入", "删除", "重命名",
                                   "重构", "实现", "添加", "部署", "安装", "执行"))


def _tool_schemas(allowed_tool_ids=None, mode="fast", mcp_ids=None):
    from core.harness_runtime import harness_runtime
    from .fast_agent import tool_schema
    from .tool_visibility import visible
    tools = sorted(harness_runtime.list_tools(), key=lambda t: getattr(t, "module_id", "") or "")
    if os.environ.get("SASES_TOOL_TIER") == "core":
        _core = {
            "file_read", "file_write", "dir_tree", "grep_code",
            "http_download", "archive_extract", "app_launch",
            "screen_capture", "screen_click", "screen_type", "run_python",
            "verify_claim", "verify_evidence", "verify_patch", "verify_syntax", "verify_ui",
        }
        tools = [t for t in tools if getattr(t, "module_id", "") in _core]
    if allowed_tool_ids is not None:
        allow = set(str(x) for x in allowed_tool_ids)
        tools = [t for t in tools if getattr(t, "module_id", "") in allow]
    tools = visible(tools)
    if str(mode or "") != "strict":
        tools = [t for t in tools if getattr(t, "module_id", "") != "todo_write"]
    schemas = [tool_schema(t) for t in tools if getattr(t, "module_id", "")]
    if mcp_ids:
        try:
            from . import mcp_client
            for sid_tool in mcp_ids:
                sid, _, tool = str(sid_tool).partition(":")
                meta = mcp_client.get_tool_meta(int(sid), tool) if tool else None
                if meta:
                    schemas.append({
                        "type": "function",
                        "function": {
                            "name": "mcp." + str(sid) + "." + tool,
                            "description": (meta.get("description") or "")[:200],
                            "parameters": meta.get("input_schema") or {"type": "object", "properties": {}},
                        },
                    })
        except Exception as _e_mcp:
            print("[mcp] schema load failed: " + str(_e_mcp))
    if str(mode or "") == "strict":
        schemas.append({
            "type": "function",
            "function": {
                "name": "subagent_batch",
                "description": "并行派生最多 3 个只读子代理；返回每个子任务的结果摘要。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "tasks": {"type": "array", "items": {"type": "object"}},
                        "max_parallel": {"type": "integer"}
                    },
                    "required": ["tasks"]
                }
            }
        })
    return schemas


async def _stream_completion(_client, _model, req_messages, schemas, tool_choice, on_token):
    """流式调用 LLM：累积 delta.content 与 delta.tool_calls，逐块透传 on_token。

    返回与非流式响应结构兼容的轻量对象（choices[0].message.content / .tool_calls、usage），
    供后续 record_from_response 与 msg.content / msg.tool_calls 复用。
    """
    stream = await asyncio.to_thread(
        _client.chat.completions.create,
        model=_model, messages=req_messages, tools=schemas or None,
        tool_choice=tool_choice,
        temperature=0.3, max_tokens=2000, stream=True,
        extra_body={"thinking": {"type": "disabled"}},
    )
    text_parts = []
    calls = {}
    usage = None
    for chunk in stream:
        try:
            if getattr(chunk, "usage", None):
                usage = chunk.usage
            choices = getattr(chunk, "choices", None) or []
            if not choices:
                continue
            delta = getattr(choices[0], "delta", None)
            if delta is None:
                continue
            piece = getattr(delta, "content", None)
            if piece:
                text_parts.append(piece)
                try:
                    await on_token(piece)
                except Exception as _e_tok:
                    print("[stream] on_token 失败: " + str(_e_tok))
            for tc in (getattr(delta, "tool_calls", None) or []):
                idx = getattr(tc, "index", 0) or 0
                slot = calls.setdefault(idx, {"id": None, "name": "", "arguments": ""})
                if getattr(tc, "id", None):
                    slot["id"] = tc.id
                fn = getattr(tc, "function", None)
                if fn is not None:
                    if getattr(fn, "name", None):
                        slot["name"] = (slot["name"] or "") + fn.name
                    if getattr(fn, "arguments", None):
                        slot["arguments"] = (slot["arguments"] or "") + fn.arguments
        except Exception as _e_chunk:
            print("[stream] 解析 chunk 失败: " + str(_e_chunk))
    try:
        stream.close()
    except Exception:
        pass

    class _Fn:
        def __init__(self, name, arguments):
            self.name = name
            self.arguments = arguments

    class _Call:
        def __init__(self, cid, name, arguments):
            self.id = cid
            self.type = "function"
            self.function = _Fn(name, arguments)

    class _Msg:
        def __init__(self, content, tool_calls):
            self.content = content
            self.tool_calls = tool_calls

    class _Choice:
        def __init__(self, message):
            self.message = message

    class _Resp:
        def __init__(self, message, usage):
            self.choices = [_Choice(message)]
            self.usage = usage

    tool_calls = [
        _Call(v.get("id") or ("call_" + str(k)), v.get("name") or "", v.get("arguments") or "")
        for k, v in sorted(calls.items())
    ]
    return _Resp(_Msg("".join(text_parts), tool_calls or None), usage)


async def _run(user_id, conversation_id, goal, allowed_tool_ids=None, max_steps=8, run_id=None, mode="fast", resume=False, supervisor_id=None, on_event=None, skill_ids=None, permissions=None, agent_id=None, subagent_agent_id=None, multi_agent=False, budget_tokens=0, on_token=None, mcp_ids=None):
    if not conversation_id:
        return {"status": "error", "content": "缺少会话", "steps": 0, "history": []}

    try:
        from .agent_compact import maybe_compact
        await maybe_compact(conversation_id, user_id)
    except Exception as _e_cp:
        print("[compact] 跳过: " + str(_e_cp))
    agent_memory.backfill(conversation_id)
    try:
        from . import ops_inspection_service
        ops_inspection_service.sync_admin_tasks(user_id, conversation_id, run_id)
    except Exception as _e_ops:
        print("[ops] task sync skipped: " + str(_e_ops))
    _client, _model = client, MODEL
    _agent_name = "default"
    if agent_id:
        try:
            from .model_runtime import resolve as _resolve_model
            _mr = _resolve_model(user_id, agent_id)
            if _mr:
                _client, _model = _mr["client"], _mr["model"]
                _agent_name = _mr.get("name") or agent_id
                print("[model] child agent=" + str(agent_id) + " model=" + _model)
        except Exception as _e_mr:
            print("[model] 子智能体模型解析失败: " + str(_e_mr))
    hist = agent_memory.history(conversation_id, run_id=(run_id if resume else None), user_id=user_id)
    try:
        from .run_context import set_current, get_current
        set_current(user_id, conversation_id, run_id, (get_current() or {}).get("run_id"), subagent_agent_id)
    except Exception as _e_ctx:
        print("[run] context 设置失败: " + str(_e_ctx))

    def _mem_append(role, content, **kw):
        kw.setdefault("run_id", run_id)
        if os.getenv("SASES_CHAT_PROJECTOR", "0") in ("1", "tools"):
            row = agent_memory.append_with_id(conversation_id, role, content, **kw)
            if row and (role == "tool" or kw.get("tool_calls")):
                try:
                    from . import chat_event_service
                    chat_event_service.project_agent_message(
                        conversation_id,
                        {"id": row["id"], "role": role, "content": content,
                         "tool_calls": kw.get("tool_calls"),
                         "tool_call_id": kw.get("tool_call_id")},
                        turn_id=run_id)
                except Exception as _e_proj:
                    print("[projector] failed: " + str(_e_proj))
            return row["seq"] if row else None
        return agent_memory.append(conversation_id, role, content, **kw)

    if not resume:
        if not hist or str(hist[-1].get("content") or "") != str(goal):
            _mem_append("user", goal)
            hist = agent_memory.history(conversation_id, run_id=(run_id if resume else None), user_id=user_id)
    else:
        # P1-7: 恢复时沿用已有 history；不要把“继续”指令再写成新目标
        pass
    _ctx_text = ""
    if os.getenv("SASES_CONTEXT_BUILDER", "0") == "1":
        try:
            from . import context_builder
            _ctx = context_builder.build(
                conversation_id, run_id=(run_id if resume else None),
                system_prompt=BASE_SYSTEM, user_id=user_id, goal=goal, mode=mode)
            hist = _ctx["messages"]
            print("[context] used=" + str(_ctx["used_tokens"]) +
                  " trimmed=" + str(_ctx["trimmed"]))
            _ctx_text = _ctx.get("context_text") or ""
        except Exception as _e_ctxb:
            print("[context] builder failed: " + str(_e_ctxb))
    messages = [{"role": "system", "content": BASE_SYSTEM}] + hist
    if _ctx_text:
        messages[0]["content"] += "\n\n" + _ctx_text
    try:
        from . import skill_service
        _sp = skill_service.prompt_for(skill_ids)
        if _sp:
            messages[0]["content"] += "\n\n" + _sp
    except Exception as _e_sk:
        print("[skill] 注入失败: " + str(_e_sk))
    try:
        from . import memory_service
        _mp = memory_service.prompt_for(user_id, conversation_id)
        if _mp:
            messages[0]["content"] += "\n\n" + _mp
        from . import personality_service
        _pp = personality_service.prompt_for(user_id)
        if _pp:
            messages[0]["content"] += "\n\n" + _pp
    except Exception as _e_mem:
        print("[memory] 注入失败: " + str(_e_mem))
    try:
        import os as _os_pr
        _role_pr = str(agent_id or supervisor_id or "")
        if _role_pr and _os_pr.environ.get("SASES_PROMPT_RUNTIME", "1") != "0":
            from .agent_prompt import suffix_for
            _pr = suffix_for(_role_pr, "agent_loop", str(conversation_id))
            if _pr.get("suffix"):
                messages[0]["content"] += _pr["suffix"]
                print("[prompt-runtime] role=" + _role_pr + " arm=" + str(_pr.get("arm")))
    except Exception as _e_pr:
        print("[prompt-runtime] failed: " + str(_e_pr))
    try:
        from .agent_context import build_runtime_context
        _runtime = ("" if os.getenv("SASES_CONTEXT_BUILDER", "0") == "1"
                    else build_runtime_context(user_id, conversation_id, goal, mode))
        if _runtime:
            if messages and messages[-1].get("role") == "user":
                messages = messages[:-1] + [{"role": "user", "content": _runtime}, messages[-1]]
            else:
                messages.append({"role": "user", "content": _runtime})
    except Exception as _e_rc:
        print("[context] runtime 注入失败: " + str(_e_rc))
    if run_id:
        try:
            from .incident_service import list_for_parent
            _incs = list_for_parent(run_id, limit=3)
            if _incs:
                _lines = ["【子 AGI 失败】先 triage：E_CONTEXT 补上下文；E_TOOL 换工具；E_PERMISSION 请求确认；E_TIMEOUT 重试；E_UNKNOWN 先重试一次。可用 subagent.retry 或 subagent.spawn 重派；同类失败两次仍不成就说明需要优化，不要把原始错误直接给用户。"]
                for _i in _incs:
                    _lines.append(f"- {_i.get('error_code')} {(_i.get('evidence') or '')[:300]}")
                _ctx = "\n".join(_lines)
                if messages and messages[-1].get("role") == "user":
                    messages = messages[:-1] + [{"role": "user", "content": _ctx}, messages[-1]]
                else:
                    messages.append({"role": "user", "content": _ctx})
        except Exception as _e_inc:
            print("[context] incident inject failed: " + str(_e_inc))
    schemas = _tool_schemas(allowed_tool_ids, mode=mode, mcp_ids=mcp_ids)
    if _is_investigation(goal) and int(max_steps) < 16:
        max_steps = 16
    used = []
    _plan_required = _needs_plan(goal, mode)
    _dirty_files = set()
    _verified_files = set()
    _ui_dirty = set()
    _ui_ok = True
    _audit_steps = 0
    _ask_suppressed = False
    _force_final = False
    _audit_nudged = False
    _action_nudged = False
    _all_schemas = schemas

    def _audit_tick(batch_calls):
        nonlocal _audit_steps, schemas, _force_final, _audit_nudged
        if batch_calls and all(c.function.name in READ_PARALLEL_TOOLS for c in batch_calls):
            _audit_steps += 1
        else:
            _audit_steps = 0
            schemas = _all_schemas
        if (_is_investigation(goal) or _is_write_task(goal)) and _audit_steps >= 3 and schemas and not _audit_nudged:
            _audit_nudged = True
            # 调查够了：撤掉只读工具，只留写/验证工具，迫使模型落地修复
            schemas = [s for s in _all_schemas
                       if (s.get("function") or {}).get("name") not in READ_PARALLEL_TOOLS]
            _gate = ("[调查够了] 已经查看 3 轮。现在开始按低风险默认修复并验证，"
                     "只读工具已收起；不要继续读文件，也不要问用户是否需要修改。")
            messages.append({"role": "user", "content": _gate})
            _mem_append("user", _gate)
        if (_is_investigation(goal) or _is_write_task(goal)) and _audit_steps >= 5 and schemas:
            _gate = ("[调查截止] 已经查看 5 轮，不要再读文件。现在只允许写文件/验证，"
                     "直接执行修复。")
            messages.append({"role": "user", "content": _gate})
            _mem_append("user", _gate)
    try:
        _plan_ctx = todo_service.format_for_prompt(conversation_id, run_id)
        if not _plan_ctx and "继续执行上一条" in str(goal):
            _plan_ctx = todo_service.format_items(todo_service.latest(conversation_id))
        if _plan_ctx and messages and messages[-1].get("role") == "user":
            messages.insert(len(messages) - 1, {"role": "user", "content": _plan_ctx})
        elif _plan_required:
            messages.append({"role": "user", "content":
                "【计划要求】这是多步骤任务。先调用 todo_write 列出步骤和验收条件，"
                "再开始执行；每完成一步更新 todo；缺少依赖就标记 blocked。"})
    except Exception as _e_plan:
        print("[todo] 注入计划失败: " + str(_e_plan))

    if multi_agent:
        _multi_gate = ("[多子智能体] 这是父任务。只要目标能拆成 2 个以上独立调查，"
                       "必须先调用 subagent 并行处理（最多 3 个），不要自己逐个读文件；"
                       "收齐子结果后统一汇总、再写文件；子任务只读，写由父任务串行完成。"
                       "最终回答必须包含“## 子任务汇总”表：子 run / 目标 / 结论 / 失败原因。")
        messages.append({"role": "user", "content": _multi_gate})
        agent_memory.append(conversation_id, "user", _multi_gate, run_id=run_id)

    _budget = int(budget_tokens or 0)
    _subagent_calls = 0
    _action_counts = {}
    _loop_suppressed = 0
    _agg_nudged = False
    if not _budget and run_id:
        try:
            from core.db import db_cursor as _dc_budget
            with _dc_budget() as _cb:
                _cb.execute("SELECT budget_tokens FROM supervisor_runs WHERE id=?", (int(run_id),))
                _r = _cb.fetchone()
            if _r:
                _budget = int(_r["budget_tokens"] or 0)
        except Exception:
            pass
    _used_tokens = 0
    _file_scope = []
    if run_id:
        try:
            from core.db import db_cursor as _dc_scope
            with _dc_scope() as _cs:
                _cs.execute("SELECT file_scope FROM supervisor_runs WHERE id=?", (int(run_id),))
                _sr = _cs.fetchone()
            if _sr and _sr["file_scope"]:
                import json as _json_scope
                _file_scope = [os.path.abspath(str(x)) for x in _json_scope.loads(_sr["file_scope"])]
        except Exception:
            pass
    _deadline = None
    if run_id:
        try:
            from core.db import db_cursor as _dc_dl
            with _dc_dl() as _cd:
                _cd.execute("SELECT deadline_at FROM supervisor_runs WHERE id=?", (int(run_id),))
                _dr = _cd.fetchone()
            if _dr and _dr["deadline_at"]:
                _deadline = str(_dr["deadline_at"])
        except Exception:
            pass

    async def _broadcast_trace(tool_name, step_no, ok, text):
        try:
            from ..api_routes.ws_routes import broadcast_to_user
            await broadcast_to_user(user_id, {
                "type": "sases_task_trace",
                "conversation_id": conversation_id,
                "step": step_no,
                "tool": tool_name,
                "ok": bool(ok),
                "text": str(text or "")[:200],
            })
        except Exception:
            pass

    for step in range(1, max_steps + 1):
        # Apply any user steering before the next model call.
        try:
            from . import steering_service
            _steer = steering_service.pop_steer(conversation_id)
            if _steer:
                _steer_msg = "[用户改方向] " + _steer
                messages.append({"role": "user", "content": _steer_msg})
                try:
                    agent_memory.append(conversation_id, "user", _steer_msg, run_id=run_id)
                except Exception:
                    pass
                print("[steer] applied at step " + str(step))
        except Exception as _e_steer:
            print("[steer] apply failed: " + str(_e_steer))
        if _deadline:
            try:
                from datetime import datetime as _dt
                if _dt.now() > _dt.fromisoformat(_deadline.replace("Z", "")):
                    return {"status": "timeout", "content": "任务超时，已停止。",
                            "steps": step - 1, "history": used}
            except Exception:
                pass
        if run_id:
            try:
                from core.db import db_cursor as _dc_hb
                with _dc_hb(commit=True) as _chb:
                    _chb.execute(
                        "UPDATE supervisor_runs SET status='running', "
                        "heartbeat_at=datetime('now'), lease_until=datetime('now','+2 minutes') "
                        "WHERE id=? AND status IN ('running','interrupted','paused','running_resumed')",
                        (int(run_id),))
            except Exception as _e_hb:
                print("[run] heartbeat failed: " + str(_e_hb))
        if run_control_service.is_cancelled(conversation_id):
            return {"status": "cancelled", "content": "任务已取消。", "steps": step - 1, "history": used}
        if run_control_service.is_paused(conversation_id):
            # P1-1: 在当前步退出，agent_messages / todo / used 全部保留
            # P1-2: 记下待恢复的 run，供“继续”复用同一个 run
            try:
                run_control_service.set_resume_target(conversation_id, run_id, goal)
            except Exception as _e_rt:
                print("[pause] 记录恢复目标失败: " + str(_e_rt))
            try:
                from . import trace_service
                trace_service.emit(run_id, conversation_id, step, "paused",
                                   content="第 " + str(step - 1) + " 步后暂停，等待继续",
                                   status="paused")
            except Exception:
                pass
            return {"status": "paused",
                    "content": "已暂停。发送“继续”可从当前进度恢复。",
                    "steps": step - 1, "history": used}
        if _force_final:
            try:
                _fm = messages + [{"role": "user", "content":
                                   "现在只用自然语言给出结论/修复结果，不要输出任何工具调用标记。"}]
                _fr = await asyncio.to_thread(
                    _client.chat.completions.create,
                    model=_model, messages=_fm, temperature=0.3, max_tokens=1200,
                    extra_body={"thinking": {"type": "disabled"}},
                )
                _txt = (_fr.choices[0].message.content or "").strip()
                _mem_append("assistant", _txt)
                return {"status": "ok", "content": _txt, "steps": step, "history": used}
            except Exception as _e_ff:
                return {"status": "error", "content": "总结失败: " + str(_e_ff),
                        "steps": step, "history": used}
        if step > 1:
            try:
                if await maybe_compact(conversation_id, user_id):
                    messages = [{"role": "system", "content": BASE_SYSTEM}] + agent_memory.history(
                        conversation_id, run_id=(run_id if resume else None), user_id=user_id)
                    try:
                        from . import memory_service
                        _mp_mid = memory_service.prompt_for(user_id, conversation_id)
                        if _mp_mid:
                            messages[0]["content"] += "\n\n" + _mp_mid
                    except Exception:
                        pass
                    print("[ctx] compacted mid-run, rebuilt messages")
            except Exception as _e_mid:
                print("[ctx] mid-run compact 失败: " + str(_e_mid))
        req_messages = messages
        pruned_count = 0
        if os.getenv("SASES_TOOL_PRUNER", "1") != "0":
            try:
                req_messages, pruned_count, freed = tool_pruner.prune_messages(messages)
                if pruned_count:
                    print("[ctx] pruned " + str(pruned_count) + " tool results, ~" + str(freed) + " tokens")
            except Exception as e:
                print("[ctx] pruner 失败: " + str(e))
        try:
            est = token_meter.measure(req_messages, tools=schemas)
            if _budget and _used_tokens + int(est.get("total") or 0) > _budget:
                return {"status": "budget_exceeded",
                        "content": "Token 预算已用完（" + str(_budget) + "）",
                        "steps": step - 1, "history": used}
            _used_tokens += int(est.get("total") or 0)
            if est["total"] > 60000 or pruned_count:
                print("[ctx] estimated tokens=" + str(est["total"]) +
                      " messages=" + str(est["messages"]) + " tools=" + str(est["tools"]))
        except Exception:
            pass
        _tool_choice = ({"type": "function", "function": {"name": "subagent"}}
                        if (multi_agent and _subagent_calls < 2 and step <= 2 and schemas)
                        else ("auto" if schemas else None))
        try:
            if on_token:
                # 流式路径：累积 delta.content / delta.tool_calls，逐块透传 on_token
                resp = await _stream_completion(_client, _model, req_messages, schemas,
                                                _tool_choice, on_token)
            else:
                resp = await asyncio.to_thread(
                    _client.chat.completions.create,
                    model=_model, messages=req_messages, tools=schemas or None,
                    tool_choice=_tool_choice,
                    temperature=0.3, max_tokens=2000,
                    extra_body={"thinking": {"type": "disabled"}},
                )
        except Exception as e:
            _summary = _record_main_failure(run_id, conversation_id, user_id, agent_id, e)
            return {"status": "error", "content": _summary, "steps": step, "history": used}

        try:
            from .llm_usage_service import record_from_response
            record_from_response(resp, user_id=user_id, conversation_id=conversation_id,
                                 purpose="loop", prefix_hash=BASE_PREFIX_HASH)
        except Exception:
            pass

        msg = resp.choices[0].message
        calls = getattr(msg, "tool_calls", None) or []
        assistant_tool_calls = [{
            "id": c.id, "type": "function",
            "function": {"name": c.function.name, "arguments": c.function.arguments},
        } for c in calls]

        if not calls:
            raw = (msg.content or "").strip()
            try:
                from .agent_question_service import parse as _ask_parse, question_meta as _ask_meta, create as _ask_create
                content, _question = _ask_parse(raw)
            except Exception:
                content, _question = raw, None
            content = content or raw
            _mem_append("assistant", content)
            messages.append({"role": "assistant", "content": content})
            if _question:
                if _is_investigation(goal) and not _ask_suppressed:
                    _ask_suppressed = True
                    _noask = ("[不要提问] 用户只给了现象。按低风险默认值继续定位/修复，"
                              "产品偏好按现有设计保留；不要要求用户选文件、选方案或确认低风险修改。")
                    messages.append({"role": "user", "content": _noask})
                    _mem_append("user", _noask)
                    if step < max_steps:
                        continue
                if not run_id:
                    try:
                        from core.db import db_cursor
                        with db_cursor(commit=True) as _c_q:
                            _c_q.execute(
                                "INSERT INTO supervisor_runs (user_id, conversation_id, supervisor_id, goal, status, current_round, max_rounds, history, task_type) "
                                "VALUES (?,?,?,?,'waiting_user',0,10,'[]','unknown')",
                                (user_id, conversation_id, supervisor_id or "sases_assistant", str(goal or "")),
                            )
                            run_id = _c_q.lastrowid
                    except Exception as _e_qr:
                        print("[ask_user] 创建 run 失败: " + str(_e_qr))
                _q_meta = _ask_meta(raw)
                qid = _ask_create(conversation_id, _question, run_id,
                                  options=_q_meta.get("options") or [],
                                  allow_input=_q_meta.get("allow_input", True),
                                  multi_select=_q_meta.get("multi_select", False))
                try:
                    from ..api_routes.ws_routes import broadcast_to_user
                    await broadcast_to_user(user_id, {
                        "type": "sases_ask_user",
                        "question_id": qid,
                        "conversation_id": conversation_id,
                        "question": _question,
                        "options": _q_meta.get("options") or [],
                        "allow_input": _q_meta.get("allow_input", True),
                        "multi_select": _q_meta.get("multi_select", False),
                    })
                except Exception as e:
                    print("[ask_user] 广播失败: " + str(e))
                return {"status": "awaiting_user", "content": content,
                        "question": _question, "question_id": qid, "run_id": run_id,
                        "steps": step, "history": used}
            # 最终门禁前重新读盘验证，不能只信任写入时的自检结果
            if mode == "strict" and _dirty_files:
                for _fp in list(_dirty_files):
                    _direct_err = _direct_syntax_error(_fp)
                    if _direct_err:
                        _verified_files.discard(_fp)
                        continue
                    try:
                        _vr2 = await tool_gateway.invoke_tool_async("verify_syntax", {"file_path": _fp})
                        if bool(getattr(_vr2, "success", False)):
                            _verified_files.add(_fp)
                        else:
                            _verified_files.discard(_fp)
                    except Exception:
                        _verified_files.discard(_fp)
            # 前端改动：本机有 Chrome 时做一次真实页面 smoke
            _ui_required = False
            if _ui_dirty and os.getenv("SASES_UI_GATE", "1") == "1":
                try:
                    from .tool_visibility import _chrome_available
                    _ui_required = bool(_chrome_available())
                except Exception:
                    _ui_required = False
            if _ui_required:
                try:
                    _uir = await tool_gateway.invoke_tool_async(
                        "verify_ui", {"action": "screenshot", "filename": "agent_selfcheck.png",
                                      "url": "http://127.0.0.1:8001/"})
                    _ui_ok = bool(getattr(_uir, "success", False))
                    _uimsg = "[自检] verify_ui 截图" + ("通过" if _ui_ok else "失败") + ": " + ", ".join(sorted(_ui_dirty))
                    messages.append({"role": "user", "content": _uimsg})
                    _mem_append("user", _uimsg)
                except Exception as _e_ui:
                    _ui_ok = False
                    print("[ui] verify_ui 失败: " + str(_e_ui))
            # 调查完但没落盘：强制进入“执行”，不要只给方案
            if (_is_investigation(goal) and _audit_nudged and not _dirty_files
                    and not _action_nudged and step < max_steps):
                _action_nudged = True
                _act = ("[不要总结] 你已经定位到问题。现在直接修改低风险文件并验证，"
                        "不要问用户是否需要修改，也不要继续只给方案。")
                messages.append({"role": "user", "content": _act})
                _mem_append("user", _act)
                continue
            # 计划门禁：多步骤任务必须有 todo；todo 还有未完成项不允许结束
            try:
                _all_todos = todo_service.get(conversation_id, run_id)
                _pending_todos = [t for t in _all_todos if t.get("status") != "completed"]
            except Exception:
                _all_todos, _pending_todos = [], []
            if mode == "strict" and _plan_required and not _all_todos:
                _pgate = ("[计划缺失] 这个任务需要 todo_write。先列出步骤并标 in_progress，"
                          "再继续执行；不能没有计划就结束。")
                messages.append({"role": "user", "content": _pgate})
                _mem_append("user", _pgate)
                if step < max_steps:
                    continue
                return {"status": "plan_required", "content": _pgate,
                        "steps": step, "history": used}
            if mode == "strict" and _pending_todos:
                _plines = "\n".join("- " + t.get("content", "") for t in _pending_todos)
                _pgate = ("[计划未完成] 还有未完成 todo：\n" + _plines
                          + "\n请继续执行并更新 todo，完成前不要结束。")
                messages.append({"role": "user", "content": _pgate})
                _mem_append("user", _pgate)
                if step < max_steps:
                    continue
                return {"status": "plan_incomplete", "content": _pgate,
                        "steps": step, "history": used}
            _unverified = _dirty_files - _verified_files
            if mode == "strict" and (_unverified or (_ui_required and not _ui_ok)):
                _lines = sorted(_unverified)
                if _ui_required and not _ui_ok:
                    _lines.append("前端 UI 截图未通过")
                _gate = ("[自检未通过] 以下检查未通过：\n- " + "\n- ".join(_lines)
                         + "\n请修复并重新验证，修复前不要结束任务。")
                messages.append({"role": "user", "content": _gate})
                _mem_append("user", _gate)
                if step < max_steps:
                    continue
                return {"status": "verification_failed", "content": _gate,
                        "steps": step, "history": used}
            review = ""
            _need_review = (mode == "strict"
                            and any(h.get("tool") in WRITE_TOOLS for h in used)
                            and os.getenv("SASES_STRICT_REVIEW", "0") == "1")
            if _need_review:
                try:
                    _rev_messages = tool_pruner.prune_messages(messages)[0]
                    if len(_rev_messages) > 21:
                        _rev_messages = [_rev_messages[0]] + _rev_messages[-20:]
                    _rev_messages = _rev_messages + [{"role": "user", "content":
                                     "请审核上面的执行结果。只回答 PASS，或列出具体问题（不超过 5 条）。"}]
                    rr = await asyncio.to_thread(
                        _client.chat.completions.create,
                        model=_model, messages=_rev_messages, temperature=0.2, max_tokens=800,
                        extra_body={"thinking": {"type": "disabled"}},
                    )
                    review = (rr.choices[0].message.content or "").strip()
                    _mem_append("assistant", review)
                except Exception as e:
                    print("[strict] 审核失败: " + str(e))
            return {"status": "ok", "content": content, "steps": step,
                    "history": used, "review": review}

        _mem_append("assistant", msg.content or "",
                            tool_calls=assistant_tool_calls or None)
        messages.append({"role": "assistant", "content": msg.content or "",
                         "tool_calls": assistant_tool_calls})

        _READ_PARALLEL = READ_PARALLEL_TOOLS
        if len(calls) > 1 and all(c.function.name in _READ_PARALLEL for c in calls):
            _batch = []
            _can_batch = True
            for c in calls:
                try:
                    _args = json.loads(c.function.arguments or "{}")
                except Exception:
                    _args = {}
                _sig = c.function.name + ":" + json.dumps(_args, ensure_ascii=False, sort_keys=True, default=str)
                if _action_counts.get(_sig, 0) >= 2:
                    _can_batch = False
                    break
                try:
                    await before_tool(user_id, conversation_id, run_id, step, c.function.name, _args)
                except ApprovalRequired:
                    _can_batch = False
                    break
                except Exception:
                    _can_batch = False
                    break
                _batch.append((c, _args))
            if _can_batch:
                _results = await asyncio.gather(
                    *[tool_gateway.invoke_tool_async(c.function.name, a) for c, a in _batch],
                    return_exceptions=True,
                )
                for (c, _args), _r in zip(_batch, _results):
                    name = c.function.name
                    if isinstance(_r, Exception):
                        ok, text = False, "ERROR: " + str(_r)
                    else:
                        ok = bool(getattr(_r, "success", False))
                        text = str(getattr(_r, "result", "") or getattr(_r, "error", ""))[:4000]
                    used.append({"step": step, "tool": name, "args": _args, "ok": ok})
                    try:
                        from . import tool_usage_service
                        tool_usage_service.record(user_id, name, ok)
                    except Exception:
                        pass
                    _mem_append("tool", text, tool_call_id=c.id)
                    messages.append({"role": "tool", "tool_call_id": c.id, "content": text})
                    await after_tool(user_id, conversation_id, run_id, step, name, _args, ok, text)
                    await _broadcast_trace(name, step, ok, text)
                    if on_event:
                        try:
                            await on_event({"tool": name, "ok": ok, "step": step})
                        except Exception:
                            pass
                _audit_tick(calls)
                continue

        # Parallel sub-agent spawn: spawn is DB-only, safe to fan out.
        _spawn_batch = []
        if multi_agent and len(calls) > 1:
            _max_par = max(1, min(4, int(os.environ.get("SASES_SUBAGENT_MAX_PER_PARENT", "3") or 3)))
            _can_spawn = _subagent_calls + len(calls) <= _max_par
            for c in calls:
                if c.function.name != "subagent":
                    _can_spawn = False
                    break
                try:
                    _a = json.loads(c.function.arguments or "{}")
                except Exception:
                    _a = {}
                if str(_a.get("action") or "") != "spawn":
                    _can_spawn = False
                    break
                _sig = c.function.name + ":" + json.dumps(_a, ensure_ascii=False, sort_keys=True, default=str)
                if _action_counts.get(_sig, 0) >= 2:
                    _can_spawn = False
                    break
                try:
                    await before_tool(user_id, conversation_id, run_id, step, c.function.name, _a)
                except Exception:
                    _can_spawn = False
                    break
                _spawn_batch.append((c, _a))
            if _can_spawn and _spawn_batch:
                _results = await asyncio.gather(
                    *[tool_gateway.invoke_tool_async(c.function.name, a) for c, a in _spawn_batch],
                    return_exceptions=True,
                )
                for (c, _a), _r in zip(_spawn_batch, _results):
                    name = c.function.name
                    _subagent_calls += 1
                    if isinstance(_r, Exception):
                        ok, text = False, "ERROR: " + str(_r)
                    else:
                        ok = bool(getattr(_r, "success", False))
                        text = str(getattr(_r, "result", "") or getattr(_r, "error", ""))[:4000]
                    _sig = name + ":" + json.dumps(_a, ensure_ascii=False, sort_keys=True, default=str)
                    _action_counts[_sig] = _action_counts.get(_sig, 0) + 1
                    used.append({"step": step, "tool": name, "args": _a, "ok": ok})
                    try:
                        from . import tool_usage_service
                        tool_usage_service.record(user_id, name, ok)
                    except Exception:
                        pass
                    _mem_append("tool", text, tool_call_id=c.id)
                    messages.append({"role": "tool", "tool_call_id": c.id, "content": text})
                    await after_tool(user_id, conversation_id, run_id, step, name, _a, ok, text)
                    await _broadcast_trace(name, step, ok, text)
                    if on_event:
                        try:
                            await on_event({"tool": name, "ok": ok, "step": step})
                        except Exception:
                            pass
                _audit_tick(calls)
                continue

        for c in calls:
            name = c.function.name
            try:
                args = json.loads(c.function.arguments or "{}")
            except Exception:
                args = {}
            _sig = name + ":" + json.dumps(args, ensure_ascii=False, sort_keys=True, default=str)
            if _action_counts.get(_sig, 0) >= 2:
                text = "LOOP_GUARD: duplicate action suppressed; change strategy."
                _mem_append("tool", text, tool_call_id=c.id)
                messages.append({"role": "tool", "tool_call_id": c.id, "content": text})
                used.append({"step": step, "tool": name, "args": args, "ok": False})
                _loop_suppressed += 1
                if _loop_suppressed >= 2:
                    return {"status": "loop_suspected",
                            "content": "检测到重复动作，已停止。请换策略或说明阻塞。",
                            "steps": step, "history": used}
                continue
            _action_counts[_sig] = _action_counts.get(_sig, 0) + 1
            _deny = None
            if _file_scope and name in ("file_write", "file_replace_range", "smart_edit"):
                _fp_scope = os.path.abspath(str(args.get("file_path") or ""))
                if _fp_scope not in _file_scope:
                    _deny = "文件不在本任务 file_scope 内: " + _fp_scope
            if permissions is not None:
                if name in ("file_write", "file_replace_range", "smart_edit") and permissions.get("write") is False:
                    _deny = "当前会话已关闭写文件权限"
                elif name == "web_fetch" and permissions.get("web") is False:
                    _deny = "当前会话已关闭联网权限"
            if _deny:
                text = "DENIED: " + _deny
                _mem_append("tool", text, tool_call_id=c.id)
                messages.append({"role": "tool", "tool_call_id": c.id, "content": text})
                used.append({"step": step, "tool": name, "ok": False})
                continue
            if name == "todo_write":
                _tr = todo_service.write(user_id, conversation_id, run_id, args.get("todos"))
                ok = bool(_tr.get("success"))
                text = json.dumps(_tr, ensure_ascii=False)[:4000]
                used.append({"step": step, "tool": name, "args": args, "ok": ok})
                try:
                    from . import tool_usage_service
                    tool_usage_service.record(user_id, name, ok)
                except Exception:
                    pass
                _mem_append("tool", text, tool_call_id=c.id)
                messages.append({"role": "tool", "tool_call_id": c.id, "content": text})
                if on_event:
                    try:
                        await on_event({"tool": name, "ok": ok, "step": step})
                    except Exception:
                        pass
                continue
            if name == "subagent_batch":
                ok = False
                try:
                    from .agent_runtime import start_children
                    from core.db import db_cursor as _dc_batch
                    with _dc_batch() as _cb:
                        _cb.execute("SELECT depth FROM supervisor_runs WHERE id=?", (run_id,))
                        _row_b = _cb.fetchone()
                    if not run_id or (_row_b and int(_row_b["depth"] or 0) > 0):
                        text = "DENIED: subagent_batch is root-only"
                    else:
                        _tasks = args.get("tasks") or []
                        _res = await start_children(run_id, _tasks, args.get("max_parallel") or 3)
                        _out = []
                        for _r in _res:
                            if isinstance(_r, Exception):
                                _out.append({"ok": False, "error": str(_r)})
                            else:
                                _out.append({"ok": True, "run_id": _r.get("run_id"), "status": _r.get("status"),
                                             "summary": ((_r.get("loop") or {}).get("content") or "")[:2000]})
                        _lines = ["[SUBAGENT_BATCH] 子任务汇总"]
                        for _item in _out:
                            if _item.get("ok"):
                                _lines.append("- #" + str(_item.get("run_id")) + " " + str(_item.get("status")) +
                                              ": " + str(_item.get("summary") or "")[:1500])
                            else:
                                _lines.append("- 失败: " + str(_item.get("error") or "")[:500])
                        text = "\n".join(_lines)[:12000]
                        ok = True
                except Exception as _e_batch:
                    text = "ERROR: " + str(_e_batch)
                used.append({"step": step, "tool": name, "args": args, "ok": ok})
                _mem_append("tool", text, tool_call_id=c.id)
                messages.append({"role": "tool", "tool_call_id": c.id, "content": text})
                if on_event:
                    try:
                        await on_event({"tool": name, "ok": ok, "step": step})
                    except Exception:
                        pass
                continue
            try:
                await before_tool(user_id, conversation_id, run_id, step, name, args)
            except ApprovalRequired as _ar:
                if run_id:
                    try:
                        from core.db import db_cursor
                        with db_cursor(commit=True) as _c_ap:
                            _c_ap.execute("UPDATE supervisor_runs SET status='awaiting_approval' WHERE id=?", (run_id,))
                    except Exception:
                        pass
                    try:
                        from . import approval_service
                        approval_service.save_pending(run_id, _ar.step, c.id, name, args)
                        _mem_append("tool", "等待审批", tool_call_id=c.id)
                    except Exception as _e_pend:
                        print("[approval] 保存待审批失败: " + str(_e_pend))
                return {"status": "awaiting_approval", "content": "等待审批：" + str(_ar.tool),
                        "step": _ar.step, "tool": _ar.tool, "steps": step, "history": used}
            _bak = None
            if name in ("file_write", "file_replace_range", "smart_edit") and isinstance(args, dict):
                _bp = str(args.get("file_path") or "")
                if _bp and os.path.isfile(_bp):
                    try:
                        _bak = _bp + ".agentbak"
                        shutil.copy2(_bp, _bak)
                    except Exception:
                        _bak = None
            import time as _time_mod
            _tool_started = _time_mod.time()
            try:
                r = await tool_gateway.invoke_tool_async(name, args)
                ok = bool(getattr(r, "success", False))
                text = str(getattr(r, "result", "") or getattr(r, "error", ""))[:4000]
            except Exception as e:
                ok, text = False, "ERROR: " + str(e)
            if not ok and _bak:
                try:
                    shutil.copy2(_bak, _bp)
                except Exception:
                    pass
            used.append({"step": step, "tool": name, "args": args, "ok": ok})
            if name in ("run_command", "shell", "bash", "terminal") and isinstance(args, dict):
                _cmd = str(args.get("command") or args.get("cmd") or "")
                if any(_x in _cmd for _x in ("build_portable", "pyinstaller", "build_and_verify")):
                    try:
                        from . import engineering_service as _eng
                        _auto_run = _eng.create_run("agent build: " + _cmd[:120], "desktop",
                                                    {"source": "agent_loop", "command": _cmd[:500]})
                        _auto_ok = bool(_eng.recent_success(_tool_started))
                        _eng.add_step(_auto_run, "build_command", "passed" if _auto_ok else "failed",
                                      command=_cmd[:500], exit_code=0 if _auto_ok else 1)
                        if not _auto_ok:
                            _eng.finish(_auto_run, "failed", "build_failed",
                                        "build did not produce a newer successful engineering run")
                            ok = False
                            text = ("[engineering gate] build command did not produce a successful "
                                    "engineering run newer than this command. Use build_and_verify.py.")
                        else:
                            _eng.finish(_auto_run, "succeeded")
                    except Exception as _eng_exc:
                        ok = False
                        text = "[engineering gate] " + str(_eng_exc)
            if name == "subagent" or str(name).startswith("subagent."):
                _subagent_calls += 1
                try:
                    import re as _re
                    from . import subagent_report_service
                    _child_id = str((args or {}).get("agent_id") or (args or {}).get("run_id") or (args or {}).get("task_id") or "")
                    if not _child_id:
                        _m = _re.search(r"['\"]?run_id['\"]?\s*[:=]\s*(\d+)", str(text or ""))
                        if _m:
                            _child_id = _m.group(1)
                    _low = str(text or "").lower()
                    _child_failed = (not ok) or any(x in _low for x in (
                        "error_code", "success: false", '"success": false', "文件不存在", "not found"))
                    _sub_status = "failed" if _child_failed else "completed"
                    subagent_report_service.report(
                        parent_run_id=str(run_id or ""),
                        subagent_run_id=_child_id,
                        agent_id=str((args or {}).get("agent_id") or ""),
                        status=_sub_status,
                        summary=text[:1500] if ok else "",
                        error="" if ok else text[:1500],
                        correlation_id="run:" + str(run_id or ""),
                    )
                except Exception as _sr_exc:
                    print("[subagent-report] failed: " + str(_sr_exc))
            try:
                from . import tool_usage_service
                tool_usage_service.record(user_id, name, ok)
            except Exception:
                pass
            _mem_append("tool", text, tool_call_id=c.id)
            messages.append({"role": "tool", "tool_call_id": c.id, "content": text})
            await after_tool(user_id, conversation_id, run_id, step, name, args, ok, text)
            await _broadcast_trace(name, step, ok, text)
            if on_event:
                try:
                    await on_event({"tool": name, "ok": ok, "step": step})
                except Exception:
                    pass

# A3: strict 写后确定性自检（Python / JS），结果必须回灌给模型
            # 语义：每个文件独立提交/回滚——成功即提交（删备份），失败只回滚当前文件，
            # 不影响同批次其它已提交文件；partial 只统计 verified 文件。
            if mode == "strict" and name in WRITE_TOOLS and isinstance(args, dict):
                _fp = str(args.get("file_path") or "")
                if _fp.lower().endswith((".py", ".js", ".mjs", ".cjs", ".jsx")):
                    _dirty_files.add(_fp)
                    if ("/static/" in _fp.replace("\\", "/") or _fp.replace("\\", "/").startswith("static/")) and _fp.lower().endswith((".js", ".html", ".css")):
                        _ui_dirty.add(_fp)
                        _ui_ok = False
                    _vok = False
                    _vres = ""
                    try:
                        _vr = await tool_gateway.invoke_tool_async("verify_syntax", {"file_path": _fp})
                        _vok = bool(getattr(_vr, "success", False))
                        _vres = getattr(_vr, "result", None) or getattr(_vr, "error", "")
                        used.append({"step": step, "tool": "verify_syntax", "ok": _vok})
                        if _vok:
                            try:
                                from .file_gate import check_frontend as _check_front
                                _fg = _check_front(_fp, _bak)
                                if not _fg.get("ok"):
                                    _vok = False
                                    _vres = _fg.get("error") or "frontend semantic error"
                                elif _bak:
                                    from .file_gate import check_structure as _check_struct
                                    _sg = _check_struct(_bak, _fp)
                                    if not _sg.get("ok"):
                                        _vok = False
                                        _vres = _sg.get("error") or "frontend structure error"
                            except Exception as _e_fg:
                                print("[gate] frontend 检查失败: " + str(_e_fg))
                    except Exception as e:
                        _vok = False
                        _vres = "verify_syntax 异常: " + str(e)
                        print("[strict] verify_syntax 失败: " + str(e))

                    if _vok:
                        # 提交：该文件已验证，删除它自己的备份，其它文件不受影响
                        _verified_files.add(_fp)
                        _vmsg = "[自检] verify_syntax 通过: " + _fp + "（已提交）"
                        if _bak:
                            try:
                                os.remove(_bak)
                            except Exception:
                                pass
                    else:
                        # 回滚：只回滚当前文件，其它已提交文件保持不动
                        _verified_files.discard(_fp)
                        _vmsg = "[自检] verify_syntax 失败: " + _fp + " -> " + str(_vres)[:800]
                        if _bak:
                            try:
                                shutil.copy2(_bak, _fp)
                                _vmsg += "（已回滚该文件）"
                                try:
                                    os.remove(_bak)
                                except Exception:
                                    pass
                            except Exception as _e_rb:
                                _vmsg += "（回滚失败: " + str(_e_rb) + "）"
                        else:
                            _vmsg += "（无备份，未回滚）"
                    try:
                        from . import engineering_service as _engw
                        _wrid = _engw.create_run("agent write: " + _fp[:120], "workspace",
                                                 {"source": "agent_loop", "file": _fp})
                        _engw.add_evidence(_wrid, "file", _fp)
                        _engw.add_step(_wrid, "syntax", "passed" if _vok else "failed",
                                       evidence={"result": str(_vres)[:1000]})
                        _engw.finish(_wrid, "succeeded" if _vok else "failed",
                                     "" if _vok else "test_failed", "" if _vok else str(_vres)[:1000])
                    except Exception as _engw_exc:
                        print("[engineering] write run failed: " + str(_engw_exc))
                    messages.append({"role": "user", "content": _vmsg})
                    _mem_append("user", _vmsg)

# partial 语义：只统计 verified（已提交）文件；已回滚/未验证文件不计入
    _committed = sorted(f for f in _verified_files if f in _dirty_files)
    if _committed:
        return {"status": "partial",
                "content": "已部分完成：已验证 " + str(len(_committed)) + " 个文件，未完成部分可继续。",
                "verified_files": _committed,
                "steps": max_steps, "history": used}
    return {"status": "max_steps", "content": "达到步数上限，未完成任务。", "steps": max_steps, "history": used}


# 写任务串行：避免多个写 run 并发改同一批文件；只读/聊天仍可并行
_WRITE_LOCK = asyncio.Lock()




def _download_intent(goal):
    import re
    text = str(goal or '')
    if '下载' not in text and 'download' not in text.lower():
        return None
    urls = re.findall(r'https?://[^\s，,。；;]+', text)
    if not urls:
        return None
    m = re.search(r'(?:到|保存到|下载到|存到)\s*[\"“]?([A-Za-z]:[\\/][^\"“\n，,。；;：]+)', text)
    if not m:
        return None
    dest = m.group(1).strip().rstrip('。；;')
    return {'url': urls[0].rstrip('。；;'), 'dest': dest}


async def _run_download_intent(goal, run_id=None):
    intent = _download_intent(goal)
    if not intent:
        return None
    from core import tool_gateway
    steps = []
    r = await tool_gateway.invoke_tool_async('http_download', {'url': intent['url'], 'save_path': intent['dest']})
    ok = bool(getattr(r, 'success', False))
    result = getattr(r, 'result', None) or getattr(r, 'error', '')
    steps.append({'tool': 'http_download', 'ok': ok, 'result': result})
    if not ok:
        return {'status': 'failed', 'content': '下载失败：' + str(result)[:500], 'steps': steps}
    lines = ['下载完成 ✅', '', 'URL：' + intent['url'], '保存路径：' + intent['dest']]
    try:
        if isinstance(result, dict):
            lines.append('文件大小：' + str(result.get('size', '?')) + ' 字节')
            if result.get('sha256'):
                lines.append('SHA256：' + str(result['sha256']))
    except Exception:
        pass
    text = goal
    if '解压' in text:
        import re
        dm = re.search(r'解压到\s*[\"“]?([A-Za-z]:[\\/][^\"“\n，,。；;：]+)', text)
        dest_dir = dm.group(1).strip().rstrip('。；;') if dm else ''
        if dest_dir:
            ex = await tool_gateway.invoke_tool_async('archive_extract', {'archive_path': intent['dest'], 'dest_dir': dest_dir})
            eok = bool(getattr(ex, 'success', False)); eres = getattr(ex, 'result', None) or getattr(ex, 'error', '')
            steps.append({'tool': 'archive_extract', 'ok': eok, 'result': eres})
            lines += ['', ('解压完成 ✅' if eok else '解压失败：' + str(eres)[:400]), '解压目录：' + dest_dir]
            if eok and '打开' in text:
                try:
                    import os, subprocess
                    if os.name == 'nt':
                        os.startfile(dest_dir)
                    else:
                        subprocess.Popen(['xdg-open', dest_dir])
                    lines.append('已打开文件夹 ✅')
                except Exception as exc:
                    lines.append('打开文件夹失败：' + str(exc)[:200])
    return {'status': 'ok', 'content': '\n'.join(lines), 'steps': steps}


async def run(user_id, conversation_id, goal, allowed_tool_ids=None, max_steps=8,
              run_id=None, mode="fast", resume=False, supervisor_id=None,
              on_event=None, skill_ids=None, permissions=None, agent_id=None,
              subagent_agent_id=None, multi_agent=False, budget_tokens=0, on_token=None,
              mcp_ids=None):
    _direct_dl = await _run_download_intent(goal, run_id=run_id)
    if _direct_dl is not None:
        return _direct_dl
    if mode == "strict" and _is_write_task(goal):
        async with _WRITE_LOCK:
            result = await _run(user_id, conversation_id, goal, allowed_tool_ids, max_steps,
                                run_id, mode, resume, supervisor_id, on_event, skill_ids, permissions, agent_id, subagent_agent_id, multi_agent, budget_tokens, on_token, mcp_ids)
    else:
        result = await _run(user_id, conversation_id, goal, allowed_tool_ids, max_steps,
                            run_id, mode, resume, supervisor_id, on_event, skill_ids, permissions, agent_id, subagent_agent_id, multi_agent, budget_tokens, on_token, mcp_ids)
    try:
        _role_exp = str(agent_id or supervisor_id or "")
        if _role_exp and isinstance(result, dict):
            from .agent_experiment_service import assign as _assign_exp, record_run as _record_exp
            _a = _assign_exp(_role_exp, "agent_loop", str(conversation_id))
            if _a.get("experiment_id"):
                _ok = str(result.get("status") or "") in ("ok", "completed", "partial")
                _record_exp(_a["experiment_id"], _a["arm"], run_id, _ok,
                            80 if _ok else 30, tokens=int(budget_tokens or 0))
    except Exception as _e_exp:
        print("[experiment] record failed: " + str(_e_exp))
    return result
