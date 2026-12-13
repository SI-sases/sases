import asyncio
import json
import os
import re
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from typing import Optional
from jose import jwt, JWTError

from ..auth_service import SECRET_KEY
from ..services import message_service

router = APIRouter(prefix="/messages", tags=["messages"])
security = HTTPBearer()

_WRITE_ACTIONS = ("改", "修改", "修复", "创建", "新建", "写入", "删除", "移除",
                  "重命名", "移动", "复制", "替换", "重构", "实现", "添加",
                  "加一个", "部署", "安装", "更新", "保存", "生成", "导出", "导入")
_READ_ACTIONS = ("读取", "查看", "看一下", "看下", "看看", "读一下", "读读",
                 "查一下", "查查", "查找", "搜索", "统计",
                 "汇总", "分析", "检查", "测试", "运行", "执行")
_OBJECT_WORDS = ("文件", "目录", "路径", "代码", "脚本", "页面", "样式", "配置",
                 "接口", "函数", "模块", "bug", "报错", "html", "js", "py", "css", "json", "md")


def _is_smalltalk(text):
    s = str(text or "").strip().lower()
    if not s:
        return True
    if len(s) > 60:
        return False
    exact = ("你好", "您好", "hi", "hello", "在吗", "在不在", "谢谢", "多谢",
             "好的", "好", "收到", "嗯", "哈哈", "再见", "拜拜", "晚安", "早安",
             "你是谁", "你能做什么", "介绍一下你自己")
    if s in exact:
        return True
    return any(s.startswith(x) for x in ("你好", "您好", "谢谢", "再见", "晚安")) and len(s) <= 20


def _looks_like_task(text):
    s = str(text or "").strip()
    if not s:
        return False
    if any(v in s for v in _WRITE_ACTIONS):
        return True
    # 提到具体文件/代码时，即使是“是什么/在哪”也交给执行链路读文件
    if re.search(r"[A-Za-z0-9_./\\-]+\.(py|js|mjs|md|json|html|css|yml|yaml|txt)\b", s, re.I):
        return True
    if any(v in s for v in _READ_ACTIONS):
        return len(s) >= 12 or any(o in s.lower() for o in _OBJECT_WORDS)
    return False



class SendMessageRequest(BaseModel):
    enabled_api_ids: list | None = None
    enabled_tool_ids: list | None = None
    enabled_skill_ids: list | None = None
    enabled_mcp_ids: list | None = None
    agent_mode: Optional[str] = None
    quote_content: Optional[str] = None
    references: Optional[list] = None
    msg_type: Optional[str] = "standard"
    attachments: Optional[list] = None
    conversation_id: Optional[int] = None
    agent_id: Optional[str] = None
    content: str
    sender_agent_id: Optional[str] = None
    mode: Optional[str] = "normal"  # normal / free / swarm
    max_steps: Optional[int] = None  # -1=不限，None=默认8
    permissions: Optional[dict] = None
    background: Optional[bool] = False
    subagent_agent_id: Optional[str] = None
    multi_agent: Optional[bool] = False
    priority: Optional[int] = 0
    budget_tokens: Optional[int] = 0
    timeout_seconds: Optional[int] = 0
    file_scope: Optional[list] = None


class ConversationCreateRequest(BaseModel):
    agent_id: Optional[str] = None
    title: Optional[str] = "新会话"


class StreamMessageRequest(BaseModel):
    conversation_id: int
    content: str
    sender_agent_id: Optional[str] = None
    msg_type: Optional[str] = "standard"
    attachments: Optional[list] = None
    quote_content: Optional[str] = None
    references: Optional[list] = None
    enabled_skill_ids: Optional[list] = None
    permissions: Optional[dict] = None


class PromptRequest(BaseModel):
    content: str
    request_id: Optional[str] = None
    sender_agent_id: Optional[str] = None
    msg_type: Optional[str] = "standard"
    permissions: Optional[dict] = None


class PinRequest(BaseModel):
    pinned: bool


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        user_id = int(payload.get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")
    return user_id


@router.get("/conversations")
async def list_conversations(user_id: int = Depends(get_current_user)):
    conversations = message_service.list_conversations(user_id)
    return {"conversations": conversations}


@router.post("/conversations")
async def create_conversation(body: ConversationCreateRequest, user_id: int = Depends(get_current_user)):
    conv_id = message_service.create_conversation(user_id, body.agent_id, body.title)
    return {"conversation_id": conv_id, "title": body.title, "agent_id": body.agent_id}


@router.get("/conversations/{conversation_id}/messages")
async def get_messages(
    conversation_id: int,
    limit: int = 50,
    offset: int = 0,
    after_id: Optional[int] = None,
    user_id: int = Depends(get_current_user)
):
    messages = message_service.get_messages(user_id, conversation_id, limit, offset, after_id)
    if messages is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    return {"messages": messages}


def _sse(obj) -> str:
    return "data: " + json.dumps(obj, ensure_ascii=False, default=str) + "\n\n"


def _persist_skills(conversation_id, skill_ids):
    if not conversation_id or skill_ids is None:
        return
    try:
        from ..db import db_cursor
        with db_cursor(commit=True) as cur:
            cur.execute("UPDATE conversations SET skill_ids=? WHERE id=?",
                        (json.dumps(list(skill_ids or []), ensure_ascii=False), int(conversation_id)))
    except Exception as e:
        print("[skills] persist failed: " + str(e))


class SteerBody(BaseModel):
    conversation_id: int
    content: str


@router.post("/steer")
async def steer_message(body: SteerBody, user_id: int = Depends(get_current_user)):
    try:
        from ..services import steering_service
        return steering_service.set_steer(body.conversation_id, body.content)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/progress")
async def message_progress(conversation_id: int, user_id: int = Depends(get_current_user)):
    """Return the active/latest supervisor run's step history for the chat progress card."""
    try:
        from ..db import db_cursor
        with db_cursor() as cur:
            cur.execute(
                "SELECT id,status,current_round,max_rounds,history,updated_at "
                "FROM supervisor_runs WHERE conversation_id=? ORDER BY id DESC LIMIT 1",
                (conversation_id,))
            row = cur.fetchone()
        if not row:
            # Fallback for normal chat: surface recent agent tool activity.
            with db_cursor() as cur:
                cur.execute(
                    "SELECT role,content,tool_calls FROM agent_messages "
                    "WHERE conversation_id=? ORDER BY id DESC LIMIT 12",
                    (conversation_id,))
                rows = list(reversed(cur.fetchall()))
            events = []
            for item in rows:
                calls = item["tool_calls"]
                if calls:
                    try:
                        parsed = json.loads(calls)
                        for call in parsed:
                            name = call.get("function", {}).get("name") if isinstance(call, dict) else ""
                            if name:
                                events.append({"text": "工具: " + str(name)})
                    except Exception:
                        pass
                elif item["role"] == "tool" and item["content"]:
                    events.append({"text": str(item["content"])[:300]})
            return {"run": {"id": None, "status": "active", "events": events[-8:]}}
        data = dict(row)
        try:
            history = json.loads(data.get("history") or "[]")
        except Exception:
            history = []
        events = []
        for item in list(history)[-8:]:
            if isinstance(item, dict):
                text = (item.get("summary") or item.get("content") or
                        item.get("tool") or item.get("action") or "")
                events.append({"text": str(text)[:500], "step": item.get("step")})
            else:
                events.append({"text": str(item)[:500]})
        return {"run": {"id": data.get("id"), "status": data.get("status"),
                        "current_round": data.get("current_round"),
                        "max_rounds": data.get("max_rounds"),
                        "events": events}}
    except Exception as exc:
        return {"run": None, "error": str(exc)}

@router.post("/stream")
async def stream_message(body: StreamMessageRequest, user_id: int = Depends(get_current_user)):
    async def gen():
        try:
            from ..services import run_control_service as _rcs_stream
            _rcs_stream.resume(body.conversation_id)
            from ..db import db_cursor
            with db_cursor() as cur:
                cur.execute("SELECT 1 FROM conversations WHERE id=? AND user_id=?",
                            (body.conversation_id, user_id))
                if not cur.fetchone():
                    yield _sse({"type": "error", "error": "会话不存在"})
                    return

            # 统一入口：只有显式执行/附件/非标准消息才进入 strict loop；
            # 其余文本仍走同一个 agent 的聊天流，不再用语义意图决定角色链。
            _text = (body.content or "").strip()
            _explicit_exec = _text.startswith(("执行：", "执行:"))
            if _explicit_exec:
                _text = _text.split("：", 1)[-1] if "：" in _text else _text.split(":", 1)[-1]
                _text = _text.strip()
            from ..db import db_cursor
            with db_cursor() as cur:
                cur.execute("SELECT agent_id FROM conversations WHERE id=? AND user_id=?",
                            (body.conversation_id, user_id))
                _conv = cur.fetchone()
            _agent_id = _conv["agent_id"] if _conv else body.sender_agent_id
            from ..services import chat_event_service as _ces
            _turn_id = _ces.create_turn(body.conversation_id, user_id)
            _ces.append_event(body.conversation_id, _turn_id, "user", {"content": body.content})
            _strict = (_explicit_exec
                       or _looks_like_task(_text)
                       or not _is_smalltalk(_text)
                       or _text.startswith("#")
                       or (body.msg_type and body.msg_type != "standard"))
            if _strict:
                from ..services.message.send import send_message
                yield _sse({"type": "status", "data": {"stage": "executing"}})
                # token 流式：agent_loop 每产生一段 delta.content 就推一个 SSE token 事件
                _token_q: asyncio.Queue = asyncio.Queue()

                async def _on_token(piece):
                    await _token_q.put(piece)

                _task = asyncio.create_task(send_message(
                    user_id=user_id, conversation_id=body.conversation_id,
                    agent_id=_agent_id,
                    content=_text, sender_agent_id=body.sender_agent_id,
                    quote_content=body.quote_content,
                    references=body.references,
                    enabled_skill_ids=body.enabled_skill_ids,
                    max_steps=16, agent_mode="strict", permissions=body.permissions,
                    on_token=_on_token))
                while True:
                    _getter = asyncio.create_task(_token_q.get())
                    _done, _ = await asyncio.wait({_getter, _task},
                                                  return_when=asyncio.FIRST_COMPLETED)
                    if _getter in _done:
                        yield _sse({"type": "token", "text": _getter.result()})
                        continue
                    _getter.cancel()
                    # 任务已结束：先排空队列里剩余的 token，再取结果
                    while not _token_q.empty():
                        yield _sse({"type": "token", "text": _token_q.get_nowait()})
                    break
                res = await _task
                _persist_skills(body.conversation_id, body.enabled_skill_ids)
                try:
                    _ces.append_event(body.conversation_id, _turn_id, "final", {"reply": res.get("assistant_reply")})
                    _ces.finish_turn(_turn_id, "completed")
                except Exception:
                    pass
                yield _sse({"type": "final", "data": res})
                return

            from ..services.chat_stream import stream_chat
            async for ev in stream_chat(user_id, body.conversation_id, body.content, body.quote_content,
                                        skill_ids=body.enabled_skill_ids, references=body.references):
                if ev.get("type") == "final":
                    try:
                        _ces.append_event(body.conversation_id, _turn_id, "final", {"reply": ev.get("assistant_reply")})
                        _ces.finish_turn(_turn_id, "completed")
                    except Exception:
                        pass
                yield _sse(ev)
        except Exception as e:
            try:
                _ces.append_event(body.conversation_id, _turn_id, "error", {"error": str(e)})
                _ces.finish_turn(_turn_id, "failed")
            except Exception:
                pass
            yield _sse({"type": "error", "error": str(e)})

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


class CancelBody(BaseModel):
    run_id: int | None = None
    keep_inbox: bool = True


@router.get("/protocol")
async def chat_protocol(user_id: int = Depends(get_current_user)):
    allow = {x.strip() for x in os.environ.get("SASES_CHAT_EVENTS_USERS", "").split(",") if x.strip()}
    if os.environ.get("SASES_CHAT_EVENTS_ALL") == "1" or str(user_id) in allow:
        return {"protocol": "events", "user_id": user_id}
    return {"protocol": "legacy", "user_id": user_id}


@router.patch("/{conversation_id}/inbox/{item_id}")
async def edit_chat_inbox_item(conversation_id: int, item_id: int, body: dict, user_id: int = Depends(get_current_user)):
    from ..db import db_cursor
    content = str((body or {}).get("content") or "").strip()
    if not content:
        raise HTTPException(status_code=400, detail="content required")
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT 1 FROM conversations WHERE id=? AND user_id=?",
                    (int(conversation_id), int(user_id)))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="conversation not found")
        cur.execute("UPDATE chat_inbox SET content=? WHERE id=? AND conversation_id=? AND status='queued'",
                    (content, int(item_id), int(conversation_id)))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="queued item not found")
        return {"ok": True, "id": int(item_id)}


@router.post("/{conversation_id}/inbox/{item_id}/cancel")
async def cancel_chat_inbox_item(conversation_id: int, item_id: int, user_id: int = Depends(get_current_user)):
    from ..db import db_cursor
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT 1 FROM conversations WHERE id=? AND user_id=?",
                    (int(conversation_id), int(user_id)))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="conversation not found")
        cur.execute("UPDATE chat_inbox SET status='cancelled' "
                    "WHERE id=? AND conversation_id=? AND status='queued'",
                    (int(item_id), int(conversation_id)))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="queued item not found")
        return {"ok": True, "id": int(item_id)}


@router.post("/{conversation_id}/inbox/clear")
async def clear_chat_inbox(conversation_id: int, user_id: int = Depends(get_current_user)):
    from ..db import db_cursor
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT 1 FROM conversations WHERE id=? AND user_id=?",
                    (int(conversation_id), int(user_id)))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="conversation not found")
        cur.execute("UPDATE chat_inbox SET status='cancelled' "
                    "WHERE conversation_id=? AND status='queued'", (int(conversation_id),))
        return {"ok": True, "cleared": cur.rowcount}


@router.get("/{conversation_id}/inbox")
async def list_chat_inbox(conversation_id: int, user_id: int = Depends(get_current_user)):
    from ..db import db_cursor
    with db_cursor() as cur:
        cur.execute("SELECT 1 FROM conversations WHERE id=? AND user_id=?",
                    (int(conversation_id), int(user_id)))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="conversation not found")
        cur.execute("SELECT id,content,status,created_at FROM chat_inbox"
                    " WHERE conversation_id=? AND status='queued' ORDER BY id",
                    (int(conversation_id),))
        rows = [dict(r) for r in cur.fetchall()]
    return {"items": rows}


@router.get("/{conversation_id}/events")
async def list_chat_events(conversation_id: int, after_seq: int = 0, limit: int = 500,
                           user=Depends(get_current_user)):
    from ..db import db_cursor
    from ..services import chat_event_service
    with db_cursor() as cur:
        cur.execute("SELECT 1 FROM conversations WHERE id=? AND user_id=?", (int(conversation_id), int(user)))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="conversation not found")
    return {"events": chat_event_service.list_events(conversation_id, after_seq=after_seq, limit=limit)}


@router.post("/{conversation_id}/cancel")
async def cancel_conversation(conversation_id: int, body: CancelBody | None = None,
                              user=Depends(get_current_user)):
    from ..services import run_control_service
    from ..db import db_cursor
    run_control_service.cancel(conversation_id)
    run_id = body.run_id if body else None
    with db_cursor(commit=True) as cur:
        if run_id:
            cur.execute("UPDATE supervisor_runs SET status='cancelled', finished_at=CURRENT_TIMESTAMP WHERE id=? AND conversation_id=?",
                        (int(run_id), int(conversation_id)))
        else:
            cur.execute("UPDATE supervisor_runs SET status='cancelled', finished_at=CURRENT_TIMESTAMP"
                        " WHERE conversation_id=? AND status IN ('running','queued','paused')",
                        (int(conversation_id),))
    try:
        from ..db import db_cursor as _dbc
        from ..services import chat_event_service as _ces
        with _dbc() as cur:
            cur.execute("SELECT id FROM chat_turns WHERE conversation_id=? AND status='running'",
                        (int(conversation_id),))
            for row in cur.fetchall():
                tid = row["id"] if isinstance(row, dict) else row[0]
                _ces.append_event(conversation_id, tid, "turn_end", {"status": "cancelled"})
                _ces.finish_turn(tid, "cancelled")
    except Exception:
        pass
    return {"ok": True, "conversation_id": conversation_id, "run_id": run_id,
            "keep_inbox": body.keep_inbox if body else True}


@router.post("/{conversation_id}/prompts")
async def accept_prompt(conversation_id: int, body: PromptRequest,
                        user_id: int = Depends(get_current_user)):
    if not str(body.content or "").strip():
        raise HTTPException(status_code=400, detail="content is required")
    from ..db import db_cursor
    from ..services import chat_turn_runner
    with db_cursor() as cur:
        cur.execute("SELECT agent_id FROM conversations WHERE id=? AND user_id=?",
                    (int(conversation_id), int(user_id)))
        conv = cur.fetchone()
    if not conv:
        raise HTTPException(status_code=404, detail="conversation not found")
    agent_id = conv["agent_id"] if isinstance(conv, dict) else conv[0]
    if body.request_id:
        with db_cursor() as cur:
            cur.execute("SELECT id,status FROM chat_turns WHERE conversation_id=? AND request_id=?",
                        (int(conversation_id), body.request_id))
            old = cur.fetchone()
            if old:
                return {"accepted": True, "duplicate": True, "conversation_id": conversation_id,
                        "turn_id": old["id"], "status": old["status"]}
            cur.execute("SELECT id FROM chat_inbox WHERE conversation_id=? AND request_id=?",
                        (int(conversation_id), body.request_id))
            if cur.fetchone():
                return {"accepted": True, "duplicate": True, "conversation_id": conversation_id,
                        "turn_id": None, "status": "queued"}
    with db_cursor() as cur:
        cur.execute("SELECT 1 FROM chat_turns WHERE conversation_id=? AND status='running' LIMIT 1",
                    (int(conversation_id),))
        running = cur.fetchone()
    if running:
        import json as _json
        with db_cursor(commit=True) as cur:
            cur.execute("INSERT INTO chat_inbox(conversation_id,request_id,content,sender_agent_id,"
                        "msg_type,permissions_json) VALUES (?,?,?,?,?,?)",
                        (int(conversation_id), body.request_id, body.content, body.sender_agent_id,
                         body.msg_type or "standard", _json.dumps(body.permissions or {}, ensure_ascii=False)))
            inbox_id = cur.lastrowid
        return {"accepted": True, "conversation_id": conversation_id, "turn_id": None,
                "inbox_id": inbox_id, "status": "queued"}
    turn_id = chat_turn_runner.start_turn(
        conversation_id, user_id, agent_id, body.content,
        sender_agent_id=body.sender_agent_id, msg_type=body.msg_type or "standard",
        permissions=body.permissions, request_id=body.request_id)
    return {"accepted": True, "conversation_id": conversation_id, "turn_id": turn_id,
            "status": "running"}


@router.post("/{conversation_id}/pause")
async def pause_conversation(conversation_id: int, user=Depends(get_current_user)):
    from ..services import run_control_service
    run_control_service.pause(conversation_id)
    return {"ok": True, "conversation_id": conversation_id}


@router.post("/{conversation_id}/resume")
async def resume_conversation(conversation_id: int, user=Depends(get_current_user)):
    from ..services import run_control_service
    run_control_service.resume(conversation_id)
    return {"ok": True, "conversation_id": conversation_id}


@router.post("/send")
async def send_message(body: SendMessageRequest, user_id: int = Depends(get_current_user)):
    if body.conversation_id and not body.background:
        from ..services import run_control_service
        run_control_service.resume(body.conversation_id)
    if body.background:
        from ..services import run_service, run_queue_service
        cid = body.conversation_id
        if not cid:
            cid = message_service.create_conversation(user_id, body.agent_id, "后台任务")
        rid = run_service.create_run(user_id, cid, "chat", body.content,
                                     supervisor_id=body.agent_id or "sases_assistant",
                                     budget_tokens=body.budget_tokens or 0,
                                     timeout_seconds=body.timeout_seconds or 0,
                                     file_scope=body.file_scope)
        await run_queue_service.enqueue(rid, 0 if body.priority is None else body.priority)
        _persist_skills(cid, body.enabled_skill_ids)
        return {"conversation_id": cid, "run_id": rid, "status": "queued", "background": True}
    _resume_id = None
    if body.conversation_id:
        try:
            from ..services.continuation_service import is_continue
            if is_continue(body.content):
                from ..services.run_control_service import find_paused_run
                _rt = find_paused_run(body.conversation_id)
                if _rt:
                    _resume_id = _rt.get("run_id")
        except Exception:
            pass
    print("[resume] route cid=" + str(body.conversation_id) + " text=" + repr(body.content[:20]) + " resume_id=" + str(_resume_id), flush=True)
    result = await message_service.send_message(
        user_id=user_id,
        conversation_id=body.conversation_id,
        agent_id=body.agent_id,
        content=body.content,
        sender_agent_id=body.sender_agent_id,
        mode=body.mode,
        enabled_api_ids=body.enabled_api_ids,
        enabled_tool_ids=body.enabled_tool_ids,
        enabled_skill_ids=body.enabled_skill_ids,
        enabled_mcp_ids=body.enabled_mcp_ids,
        agent_mode=body.agent_mode,
        quote_content=body.quote_content,
        references=body.references,
        max_steps=body.max_steps,
        msg_type=body.msg_type,
        attachments=body.attachments,
        permissions=body.permissions,
        force_strict=(str(body.agent_mode or "").lower() == "strict"),
        resume_run_id=_resume_id,
        subagent_agent_id=body.subagent_agent_id,
        multi_agent=body.multi_agent,
        budget_tokens=body.budget_tokens or 0,
        timeout_seconds=body.timeout_seconds or 0,
    )
    _persist_skills(result.get("conversation_id") or body.conversation_id, body.enabled_skill_ids)
    try:
        from .ws_routes import broadcast_to_user
        await broadcast_to_user(user_id, {
            'type': 'new_message',
            'conversation_id': result.get('conversation_id'),
            'user_message': result.get('user_message'),
            'assistant_reply': result.get('assistant_reply'),
            'agent_id': result.get('agent_id'),
            'sender_agent_id': result.get('sender_agent_id'),
        })
    except Exception as _e:
        print('[ws] send push failed:', _e)

    # v0.38.0: 返回 write_hlc 供前端读己之写
    try:
        from ..db import db_cursor as _dbc
        _cid_hlc = result.get('conversation_id') if isinstance(result, dict) else None
        if _cid_hlc:
            with _dbc() as _cur_hlc:
                _cur_hlc.execute(
                    "SELECT hlc_ts FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT 1",
                    (_cid_hlc,)
                )
                _row_hlc = _cur_hlc.fetchone()
                if _row_hlc and _row_hlc["hlc_ts"]:
                    result['write_hlc'] = _row_hlc["hlc_ts"]
    except Exception as _e_hlc:
        print('[hlc] write_hlc 附加失败:', _e_hlc)

    return result


@router.post("/{conversation_id}/read")
async def mark_read(conversation_id: int, user_id: int = Depends(get_current_user)):
    message_service.mark_conversation_read(user_id, conversation_id)
    return {"status": "read"}


@router.post("/{conversation_id}/pin")
async def toggle_pin(conversation_id: int, body: PinRequest, user_id: int = Depends(get_current_user)):
    message_service.toggle_pin_conversation(user_id, conversation_id, body.pinned)
    return {"status": "updated"}


@router.delete("/{conversation_id}")
async def delete_conversation(conversation_id: int, user_id: int = Depends(get_current_user)):
    message_service.delete_conversation(user_id, conversation_id)
    return {"status": "deleted"}


# ============ FIX_MENU_V2_DELETE: 单条消息删除 ============
@router.delete("/message/{message_id}")
async def delete_single_message(message_id: int, user_id: int = Depends(get_current_user)):
    """删除单条消息（只能删自己会话里的）"""
    from ..db import db_cursor
    _uid = user_id
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT id FROM messages WHERE id = ?", (message_id,))
        if not cur.fetchone():
            raise HTTPException(404, "消息不存在")
        cur.execute(
            "SELECT m.id FROM messages m "
            "JOIN conversations c ON m.conversation_id = c.id "
            "WHERE m.id = ? AND c.user_id = ?",
            (message_id, _uid),
        )
        if not cur.fetchone():
            raise HTTPException(403, "无权删除该消息")
        cur.execute("DELETE FROM messages WHERE id = ?", (message_id,))
    return {"status": "deleted", "message_id": message_id}


# ============ FIX_EXECUTE_V2: 帮我执行 - 生成 #4 指令 ============
from pydantic import BaseModel as _BM_v2
from typing import List as _List_v2, Optional as _Opt_v2

class _SuggestExecReq(_BM_v2):
    messages: _Opt_v2[_List_v2[dict]] = None
    content: _Opt_v2[str] = None

@router.post("/messages/suggest-execute")
async def suggest_execute_route(body: _SuggestExecReq, user: dict = Depends(get_current_user)):
    """根据最近聊天上下文生成 #4 执行指令"""
    from ..config import MODEL_NAME as MODEL
    from openai import OpenAI
    import os as _os_v2

    _msgs = body.messages or []
    if not _msgs and body.content:
        _msgs = [{"role": "user", "content": body.content}]

    if not _msgs:
        raise HTTPException(400, "缺少上下文")

    _ctx = ""
    for m in _msgs[-8:]:
        _who = "用户" if m.get("role") == "user" else "AI"
        _t = str(m.get("content", ""))[:1500]
        if _t:
            _ctx += _who + ": " + _t + "\n\n"

    _prompt = (
        "你是 SASES 的执行指令生成助手。用户刚在聊天中谈论了下面的内容，现在想让系统实际执行。\n\n"
        "【最近对话】\n" + _ctx + "\n"
        "【任务】\n"
        "请生成一条 #4 执行指令，让系统能理解并执行。严格按以下格式：\n"
        "#4: <一句话目标>。背景是 <必要背景（谁在哪个文件里改什么）>。"
        "要求：1. <具体步骤（点名文件+函数+动作）>。2. <验证方式（verify_syntax / grep / 跑测试）>。\n\n"
        "规则：\n"
        "- 必须有明确目标（不是\"优化逻辑\"这种模糊描述）\n"
        "- 必须点名文件路径或函数名\n"
        "- 必须包含验证步骤\n"
        "- 提炼整合上下文，不要照搬原话\n"
        "- 只输出 #4 指令本身，不要任何解释、不要 markdown 代码块、不要注释\n"
        "- 指令长度控制在 200-500 字\n"
    )

    try:
        _client = OpenAI(
            api_key=_os_v2.environ.get("DEEPSEEK_API_KEY", ""),
            base_url=_os_v2.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
        )
        _resp = await asyncio.to_thread(
            _client.chat.completions.create,
            model=MODEL,
            messages=[{"role": "user", "content": _prompt}],
            temperature=0.3,
            max_tokens=800,
        )
        _out = (_resp.choices[0].message.content or "").strip()
        import re as _re_legacy
        _out = _re_legacy.sub(r"^\s*#4(?:\[[^\]]*\])?\s*[:：]?\s*", "", _out).strip()
        # 清理可能的代码块包裹
        if _out.startswith("```"):
            _lines = _out.split("\n")
            _lines = _lines[1:]
            if _lines and _lines[-1].strip() == "```":
                _lines = _lines[:-1]
            _out = "\n".join(_lines).strip()
        print("[suggest-execute] 生成指令长度=" + str(len(_out)))
        return {"instruction": _out, "task": _out, "deprecated": True}
    except Exception as e:
        print("[suggest-execute] 生成失败: " + str(e))
        # Compatibility fallback: never emit a #4 control prefix.
        _fallback = "请根据以下内容执行：" + (_msgs[-1].get("content", "")[:400] if _msgs else "")
        return {"instruction": _fallback, "task": _fallback, "deprecated": True}
