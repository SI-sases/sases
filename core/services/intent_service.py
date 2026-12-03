# core/services/intent_service.py
# -*- coding: utf-8 -*-
"""Lightweight intent routing for natural-language SASES messages."""
from __future__ import annotations

import re
from datetime import datetime, timedelta

_TASK_WORDS = ("改", "实现", "修复", "重构", "迁移", "部署", "删除", "写入",
               "加一个", "优化", "替换", "创建", "打开", "执行", "运行")
_SETTING_WORDS = ("以后都", "关闭联网", "打开联网", "允许改文件", "禁止改文件", "设置")

# 12:20 / 12.20 / 12点20分 / 12点
_TIME_RE = re.compile(
    r"(?:(今天|仅今天|明天)\s*)?(\d{1,2})\s*(?:点|:|：|\.)\s*(\d{1,2})?\s*分?"
)
_SCHEDULE_HINTS = ("定时", "提醒", "每天", "每日", "每周", "仅今天", "今天", "明天")


def _parse_schedule(text: str) -> dict | None:
    s = str(text or "").strip()
    if not s or not any(k in s for k in _SCHEDULE_HINTS):
        return None
    m = _TIME_RE.search(s)
    if not m:
        return None
    day_word, hour_s, minute_s = m.group(1) or "", m.group(2), m.group(3)
    hour, minute = int(hour_s), int(minute_s or 0)
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    # Task text is what follows the time; fall back to the whole request.
    task = s[m.end():].strip(" ，,、:：。")
    if not task:
        task = s
    now = datetime.now()
    one_time = day_word in ("今天", "仅今天", "明天") or "仅今天" in s
    if day_word == "明天":
        target = (now + timedelta(days=1)).replace(hour=hour, minute=minute, second=0, microsecond=0)
    else:
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if target <= now and one_time:
            # A one-time time already passed today cannot be scheduled today.
            return {"intent": "schedule", "invalid": "time_passed", "task": task,
                    "hour": hour, "minute": minute}
    if "每周" in s:
        wd = 0
        for i, name in enumerate(("一", "二", "三", "四", "五", "六", "日", "天")):
            if "周" + name in s:
                wd = i % 7
                break
        return {"intent": "schedule", "mode": "strict", "confidence": 0.95,
                "task": task, "weekly": {"weekday": wd, "hour": hour, "minute": minute},
                "one_time": False}
    if "每天" in s or "每日" in s:
        return {"intent": "schedule", "mode": "strict", "confidence": 0.95,
                "task": task, "daily": {"hour": hour, "minute": minute},
                "one_time": False}
    return {"intent": "schedule", "mode": "strict", "confidence": 0.9,
            "task": task, "one_time_at": target.isoformat(timespec="minutes"),
            "one_time": True}


def route_intent(content: str) -> dict:
    s = (content or "").strip()
    if not s:
        return {"intent": "chat", "mode": "fast", "confidence": 0.5, "reason": "empty"}

    scheduled = _parse_schedule(s)
    if scheduled:
        return scheduled

    if any(k in s for k in _SETTING_WORDS):
        return {"intent": "setting", "mode": "fast", "confidence": 0.7, "reason": "setting words"}
    if any(k in s for k in _TASK_WORDS):
        return {"intent": "task", "mode": "auto", "confidence": 0.8, "reason": "task words"}
    return {"intent": "chat", "mode": "fast", "confidence": 0.6, "reason": "default"}


# Compatibility helpers used by message/send.py.
_OBVIOUS_CHAT = (
    "你好", "您好", "嗯", "哈哈", "hello", "hi", "在吗", "谢谢", "感谢",
    "好的", "收到", "ok", "okay", "早上好", "晚上好", "早安", "晚安",
)


def _is_obvious_chat(content: str) -> bool:
    text = (content or "").strip().lower()
    if not text:
        return False
    if len(text) > 30:
        return False
    return any(text == word or text.startswith(word) for word in _OBVIOUS_CHAT)


# Task/execution intent used by message/send.py.
_TASK_VERBS = (
    "打开", "执行", "运行", "启动", "停止", "重启", "部署", "安装", "创建",
    "新建", "修改", "修复", "删除", "发送", "上传", "下载", "实现", "重构",
    "迁移", "配置", "设置", "根据前面", "根据刚才", "继续上一步",
)


async def is_task_intent(content: str, conversation_id=None) -> bool:
    text = str(content or "").strip()
    if not text:
        return False
    if route_intent(text).get("intent") in ("task", "schedule"):
        return True
    return any(word in text for word in _TASK_VERBS)


async def is_task_intent_with_history(content: str, conversation_id=None) -> bool:
    text = str(content or "").strip()
    if await is_task_intent(text, conversation_id):
        return True
    if any(k in text for k in ("能做到吗", "可以吗", "然后呢", "接着", "刚才", "前面", "这个")):
        return True
    if not _is_obvious_chat(text) and len(text) >= 6:
        llm = await _llm_task_intent(text, conversation_id)
        if llm is not None:
            return bool(llm)
    return False


async def _llm_task_intent(content: str, conversation_id=None):
    """Optional LLM JSON classifier, used only for ambiguous execution-like text."""
    try:
        from core.db import db_cursor
        if not conversation_id:
            return None
        with db_cursor() as cur:
            cur.execute("SELECT agent_id FROM conversations WHERE id=?", (conversation_id,))
            row = cur.fetchone()
        agent_id = row["agent_id"] if row else None
        if not agent_id:
            return None
        with db_cursor() as cur:
            cur.execute("SELECT * FROM model_configs WHERE id=?", (agent_id,))
            model_row = cur.fetchone()
        if not model_row:
            return None
        from .message.model_call import call_model_with_config
        prompt = (
            "Classify the user's message for an automation agent. Return JSON only: "
            '{"intent":"task"|"chat","confidence":0.0}. '
            "task means the user asks the agent to execute/change/control/open/deploy something. "
            "chat means a question, explanation, or general conversation.\n"
            "Message: " + str(content or "")[:2000]
        )
        reply = await call_model_with_config(dict(model_row), prompt)
        import json
        start, end = reply.find("{"), reply.rfind("}")
        if start < 0 or end < start:
            return None
        data = json.loads(reply[start:end + 1])
        if str(data.get("intent")) == "task" and float(data.get("confidence") or 0) >= 0.55:
            return True
        return False
    except Exception:
        return None


def classify_session_intent(content: str, conversation_id=None):
    text = (content or "").strip().lower()
    if not text:
        return None
    if any(k in text for k in ("取消任务", "停止任务", "cancel")):
        return "cancel"
    if any(k in text for k in ("暂停任务", "暂停", "pause")):
        return "pause"
    if any(k in text for k in ("继续任务", "继续", "恢复", "resume")):
        return "resume"
    if any(k in text for k in ("进度", "状态", "做到哪", "progress", "status")):
        return "query"
    return None


# Natural-language action routing used by /chat/intent and /chat/actions.
# Legacy "#4" is stripped but never used as an execution trigger.
_LEGACY_PREFIX = re.compile(r"^\s*#4(?:\[[^\]]*\])?\s*[:：]?\s*", re.I)
_DRAFT_WORDS = ("起草", "写一", "写段", "回复", "话术", "拟一", "draft", "rewrite")
_QUERY_WORDS = ("状态", "健康", "查一下", "查看", "多少", "在哪", "status", "health", "list")
_EXEC_WORDS = ("执行", "修改", "改成", "删除", "部署", "上传", "重启", "启动", "安装",
               "运行", "修复", "帮我改", "改配置", "改文件", "deploy", "restart",
               "delete", "upload")
_DESTRUCTIVE_WORDS = ("删除", "清空", "覆盖", "格式化", "drop", "rm ", "delete")


def classify_action(text: str, explicit: str | None = None) -> dict:
    raw = str(text or "").strip()
    legacy = bool(_LEGACY_PREFIX.match(raw))
    body = _LEGACY_PREFIX.sub("", raw).strip()
    low = body.lower()
    if explicit in ("chat", "draft", "query", "plan", "execute"):
        intent, confidence = explicit, 1.0
    elif any(k in low for k in _DESTRUCTIVE_WORDS):
        intent, confidence = "plan", 0.9
    elif any(k in low for k in _EXEC_WORDS):
        intent, confidence = "plan", 0.82
    elif any(k in low for k in _DRAFT_WORDS):
        intent, confidence = "draft", 0.82
    elif any(k in low for k in _QUERY_WORDS):
        intent, confidence = "query", 0.78
    elif body.endswith(("?", "？")):
        intent, confidence = "chat", 0.75
    else:
        intent, confidence = "chat", 0.6
    risk = "destructive" if any(k in low for k in _DESTRUCTIVE_WORDS) else (
        "write" if intent in ("plan", "execute") else "read")
    return {"intent": intent, "confidence": confidence,
            "requires_action": intent in ("plan", "execute"),
            "risk": risk, "legacy_prefix": legacy, "text": body}
