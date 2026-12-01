"""Scheduled agent-goal target.

This is a thin target adapter. It does not implement another agent loop: the
existing run_service / agent_loop is reused, with the scheduled goal as input.
"""
from __future__ import annotations

import json


async def run_agent_goal(task: dict, goal: str) -> dict:
    from ..db import db_cursor
    from .message.conversations import create_conversation
    from . import run_service

    cfg = task.get("target_config") or {}
    if isinstance(cfg, str):
        try:
            cfg = json.loads(cfg)
        except Exception:
            cfg = {}
    window = str(cfg.get("window") or "").strip()
    user_id = int(task.get("user_id") or 0)
    params = json.loads(task.get("task_params") or "{}")
    cid = params.get("conversation_id")
    if not cid:
        cid = create_conversation(user_id, params.get("supervisor_id") or "sases_assistant",
                                  "定时任务")
    if window:
        try:
            from agi.remote_gui import focus
            focus(window)
        except Exception as exc:
            print("[schedule] focus failed: " + str(exc))
    allowed = cfg.get("allowed_tools") or [
        "screen_capture", "screen_vision", "screen_click", "screen_type", "screen_agent",
    ]
    prompt = (
        "你在执行一个定时桌面任务。\n"
        f"目标窗口：{window or '(未指定)'}\n"
        f"任务：{goal}\n"
        "只操作目标窗口；先用 screen_capture 截屏，再用 screen_vision 定位输入框和发送按钮，"
        "必须用 screen_type 工具完成输入和发送（不要只点击），然后截图验证输入框为空且出现新消息。"
        "找不到控件时重试并报告，不要点击无关区域。最多使用 8 步。"
    )
    result = await run_service.run_once(
        user_id, int(cid), prompt, source="schedule",
        supervisor_id=params.get("supervisor_id") or "sases_assistant",
        max_steps=int(cfg.get("max_steps") or 8),
        allowed_tool_ids=allowed,
        finish=True,
    )
    return {
        "ok": str(result.get("status")) == "completed",
        "target": "agent_goal",
        "window": window,
        "conversation_id": int(cid),
        "run_id": result.get("run_id"),
        "status": result.get("status"),
        "loop": result.get("loop") or {},
    }
