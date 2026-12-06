"""Chat Action v2: plan/draft confirm before reply or execution."""
from __future__ import annotations

import time
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .auth_routes import get_current_user
from ..services import chat_service, intent_service

router = APIRouter(prefix="/chat/actions", tags=["chat-actions"])

_ACTIONS: dict[str, dict] = {}
_TTL = 1800


class PlanBody(BaseModel):
    kind: str = ""
    conversation_id: Optional[int] = None
    message_id: Optional[str] = None
    agent_id: Optional[str] = None
    personality: str = ""
    text: str = ""
    messages: Optional[list[dict]] = None


def _clean() -> None:
    now = time.time()
    for key in [k for k, v in _ACTIONS.items() if v.get("expires", 0) < now]:
        _ACTIONS.pop(key, None)


def _store(kind: str, user_id: int, draft: str, meta: dict) -> dict:
    _clean()
    action_id = "act_" + uuid.uuid4().hex[:16]
    item = {
        "action_id": action_id,
        "kind": kind,
        "status": "draft",
        "draft": draft,
        "requires_confirmation": True,
        "user_id": user_id,
        "created": time.time(),
        "expires": time.time() + _TTL,
        **meta,
    }
    _ACTIONS[action_id] = item
    return item


@router.post("/intent")
async def classify(body: PlanBody, user: dict = Depends(get_current_user)):
    return intent_service.classify_action(body.text or "", body.kind or None)


@router.post("/plan")
async def plan(body: PlanBody, user: dict = Depends(get_current_user)):
    text = body.text or ""
    if body.messages:
        text = text or "\n".join(str(m.get("content") or "") for m in body.messages[-3:])
    routed = intent_service.classify_action(text, body.kind or None)
    if not body.kind:
        kind = "execute" if routed["requires_action"] else "reply"
    else:
        kind = (body.kind or "reply").strip().lower()
    if kind not in ("reply", "execute"):
        raise HTTPException(400, "unsupported action kind")
    context = ""
    if body.messages:
        context = "\n".join(f"{m.get('role')}: {m.get('content')}" for m in body.messages[-8:])
    if not context:
        context = body.text or ""
    try:
        if kind == "reply":
            if body.agent_id:
                draft = await chat_service.call_agent_chat(int(user["id"]), body.agent_id, context)
            else:
                draft = await chat_service.call_default_agent_chat(int(user["id"]), context)
            return _store("reply", int(user["id"]), str(draft), {"model": body.agent_id or "default", "intent": routed})
        prompt = (
            "你是 SASES 执行规划器。根据下面的对话，输出一份可审阅的执行计划。"
            "不要执行，不要声称已执行；用简短中文列出：目标、步骤、涉及文件/工具、风险。\n\n" + context
        )
        draft = await chat_service.call_default_agent_chat(int(user["id"]), prompt)
        return _store("execute", int(user["id"]), str(draft), {"model": "default", "intent": routed})
    except Exception as exc:
        raise HTTPException(503, "action_planner_unavailable: " + str(exc))


def _get(action_id: str, user: dict) -> dict:
    item = _ACTIONS.get(action_id)
    if not item or item["user_id"] != int(user["id"]):
        raise HTTPException(404, "action not found")
    if item["expires"] < time.time():
        _ACTIONS.pop(action_id, None)
        raise HTTPException(410, "action expired")
    return item


@router.get("/{action_id}")
async def get_action(action_id: str, user: dict = Depends(get_current_user)):
    return _get(action_id, user)


@router.post("/{action_id}/confirm")
async def confirm(action_id: str, user: dict = Depends(get_current_user)):
    item = _get(action_id, user)
    item["status"] = "confirmed"
    item["confirmed_at"] = time.time()
    return item


@router.post("/{action_id}/cancel")
async def cancel(action_id: str, user: dict = Depends(get_current_user)):
    item = _get(action_id, user)
    item["status"] = "cancelled"
    _ACTIONS.pop(action_id, None)
    return {"ok": True, "action_id": action_id}


@router.post("/{action_id}/regenerate")
async def regenerate(action_id: str, user: dict = Depends(get_current_user)):
    item = _get(action_id, user)
    return {"ok": False, "error": "use /plan again", "action_id": action_id}
