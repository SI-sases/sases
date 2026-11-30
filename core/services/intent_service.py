# core/services/intent_service.py
# -*- coding: utf-8 -*-
"""UX-1: 轻量意图识别，让用户不用记 # 前缀。"""
import re

_TASK_WORDS = ("改", "实现", "修复", "重构", "迁移", "部署", "删除", "写入", "加一个", "优化", "替换")
_SETTING_WORDS = ("以后都", "关闭联网", "打开联网", "允许改文件", "禁止改文件", "设置")

_DAILY_RE = re.compile(r"^(?:每天|每日)\s*(\d{1,2})\s*点(?:(\d{1,2})\s*分)?\s*(.+)$")
_WEEKLY_RE = re.compile(r"^每周([一二三四五六日天])\s*(\d{1,2})\s*点(?:(\d{1,2})\s*分)?\s*(.+)$")
_WEEK_MAP = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}


def route_intent(content: str) -> dict:
    s = (content or "").strip()
    if not s:
        return {"intent": "chat", "mode": "fast", "confidence": 0.5, "reason": "empty"}

    m = _DAILY_RE.match(s)
    if m:
        h = int(m.group(1))
        minute = int(m.group(2) or 0)
        task = m.group(3).strip()
        if 0 <= h <= 23 and 0 <= minute <= 59 and task:
            return {"intent": "schedule", "mode": "strict", "confidence": 0.95,
                    "normalized": "每天%d点%d分 %s" % (h, minute, task)}

    m = _WEEKLY_RE.match(s)
    if m:
        wd = _WEEK_MAP.get(m.group(1), 0)
        h = int(m.group(2))
        minute = int(m.group(3) or 0)
        task = m.group(4).strip()
        if 0 <= h <= 23 and task:
            return {"intent": "schedule", "mode": "strict", "confidence": 0.9,
                    "normalized": None, "weekly": {"weekday": wd, "hour": h, "minute": minute, "task": task}}

    if any(k in s for k in _SETTING_WORDS):
        return {"intent": "setting", "mode": "fast", "confidence": 0.7, "reason": "setting words"}

    if any(k in s for k in _TASK_WORDS):
        return {"intent": "task", "mode": "auto", "confidence": 0.8, "reason": "task words"}

    return {"intent": "chat", "mode": "fast", "confidence": 0.6, "reason": "default"}


# Compatibility helpers used by message/send.py.
_OBVIOUS_CHAT = (
    "你好", "您好", "嗨", "哈喽", "hello", "hi", "在吗", "谢谢", "感谢",
    "好的", "收到", "嗯", "ok", "okay", "早上好", "晚上好", "早安", "晚安",
)


def _is_obvious_chat(content: str) -> bool:
    text = (content or "").strip().lower()
    if not text:
        return False
    if len(text) > 30:
        return False
    return any(text == word or text.startswith(word) for word in _OBVIOUS_CHAT)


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


# Task/execution intent used by message/send.py.
_TASK_VERBS = (
    "打开", "执行", "运行", "启动", "停止", "重启", "部署", "安装", "创建",
    "新建", "修改", "修复", "删除", "发送", "上传", "下载", "打开浏览器",
    "实现", "重构", "迁移", "配置", "设置", "根据前面", "根据刚才", "继续上一步",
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
    # Short follow-ups that refer to the previous turn are execution requests.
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
        import json, re
        start, end = reply.find("{"), reply.rfind("}")
        if start < 0 or end < start:
            return None
        data = json.loads(reply[start:end + 1])
        if str(data.get("intent")) == "task" and float(data.get("confidence") or 0) >= 0.55:
            return True
        return False
    except Exception:
        return None
