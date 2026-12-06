import asyncio

from core.services.message import direct_channel as dc
from core.services.message import router

PROMPT = r"帮我看一下D:\xiaomai\翻墙这个路径的Clash pcVPN配置里面第3行内容是什么"


def test_extracts_absolute_path_with_chinese_and_spaces():
    assert dc._extract_abs_path(PROMPT) == r"D:\xiaomai\翻墙"


def test_directory_and_line_routes_to_matching_config():
    intent = dc.local_path_intent(PROMPT)
    assert intent is not None
    assert intent["tool"] in ("file_read", "dir_tree")
    assert intent["params"].get("path") or intent["params"].get("file_path")


def test_absolute_path_is_not_fast_mode():
    assert router.should_fast("fast", PROMPT) is False
    assert dc.is_local_path_request(PROMPT) is True


def test_try_direct_executes_local_intent(monkeypatch):
    calls = []
    async def fake_execute(tool, params):
        calls.append((tool, params))
        return "line3"
    monkeypatch.setattr(dc, "execute_direct", fake_execute)
    monkeypatch.setattr(dc, "local_path_intent", lambda content: {"direct": True, "tool": "file_read",
                                                                 "params": {"file_path": "D:/x.txt", "lines": [3]}})
    ok, result = asyncio.run(dc.try_direct(PROMPT))
    assert ok and result == "line3"
    assert calls[0][0] == "file_read"


def test_write_intent_requires_filename_for_directory():
    import os
    home = os.path.abspath(os.path.expanduser("~")).replace("\\", "/")
    prompt = "帮我在" + home + "/Desktop/ZH创建一个文件内容如下\nhello"
    intent = dc.local_path_intent(prompt)
    assert intent["tool"] == "answer"


def test_write_intent_for_file_returns_file_write():
    import os
    home = os.path.abspath(os.path.expanduser("~")).replace("\\", "/")
    prompt = "帮我在" + home + "/Desktop/x.txt创建一个文件内容如下\nhello"
    intent = dc.local_path_intent(prompt)
    assert intent["tool"] == "file_write"
    assert intent["params"]["content"].startswith("hello")
