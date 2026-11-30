import asyncio

from core.services.intent_service import is_task_intent


def test_execution_request_is_task():
    assert asyncio.run(is_task_intent("在 UU 远程窗口打开 Edge")) is True


def test_plain_chat_is_not_task():
    assert asyncio.run(is_task_intent("你好，介绍一下你自己")) is False
