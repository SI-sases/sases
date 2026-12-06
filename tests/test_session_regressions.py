"""Regression cases extracted from real SASES interactions."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(module):
    path = ROOT / "harness_modules" / module / "main.py"
    spec = importlib.util.spec_from_file_location(module, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_e01_user_home_read_allowed(tmp_path):
    f = tmp_path / "manifest.json"
    f.write_text('{\n  "a": 1,\n  "b": 2,\n  "edit_file",\n}', encoding="utf-8")
    mod = _load("file_read")
    out = mod.run({"file_path": str(f), "lines": [4]})
    assert out["success"] is True
    assert "edit_file" in out["content"]


def test_e02_missing_file_is_reported(tmp_path):
    mod = _load("file_read")
    out = mod.run({"file_path": str(tmp_path / "missing.json"), "lines": [3]})
    assert out["success"] is False


def test_e03_write_directory_asks_for_filename(tmp_path):
    from core.services.message import direct_channel as dc
    prompt = "帮我在" + str(tmp_path) + "创建一个文件内容如下\nhello"
    intent = dc.local_path_intent(prompt)
    assert intent["tool"] == "answer"


def test_e04_write_file_uses_file_write(tmp_path):
    from core.services.message import direct_channel as dc
    target = tmp_path / "cdk.sh"
    prompt = "帮我在" + str(target) + "创建一个文件内容如下\necho hi"
    intent = dc.local_path_intent(prompt)
    assert intent["tool"] == "file_write"
    assert intent["params"]["content"].startswith("echo hi")


def test_e05_non_hash_has_no_legacy_fallback():
    text = (ROOT / "core" / "services" / "message" / "send.py").read_text(encoding="utf-8")
    assert "falling back to legacy" not in text
    assert "AgentRuntime 执行失败" in text


def test_e06_log_analyst_is_read_only():
    mod = _load("subagent")
    assert mod._role_spec("log_analyst")["tools"] == ["file_read", "grep_code", "dir_tree"]
