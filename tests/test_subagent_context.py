import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("subagent_tool", ROOT / "harness_modules" / "subagent" / "main.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_file_context_uses_lines(tmp_path):
    p = tmp_path / "log.txt"
    p.write_text("one\ntwo\nthree\n", encoding="utf-8")
    out = mod._format_context([{"type": "file", "path": str(p), "lines": "2-3"}])
    assert "two" in out and "three" in out
    assert "one" not in out


def test_sensitive_file_is_skipped(tmp_path):
    p = tmp_path / ".env"
    p.write_text("SECRET=1\n", encoding="utf-8")
    out = mod._format_context([{"type": "file", "path": str(p)}])
    assert "skipped" in out.lower()


def test_parse_structured_result():
    data = mod._parse_structured('{"summary":"ok","findings":[1]}', {"summary": "string"})
    assert data["summary"] == "ok"
    assert mod._parse_structured("not json", {"summary": "string"}) is None


def test_validate_result_schema():
    assert mod._validate_schema({"summary": "ok"}, {"summary": "string"}) == []
    errors = mod._validate_schema({"summary": 1}, {"summary": "string"})
    assert errors and errors[0].startswith("type:summary")
    assert mod._validate_schema({}, {"summary": "string"}) == ["missing:summary"]


def test_subagent_roles_are_read_only():
    assert mod._role_spec("log_analyst")["tools"] == ["file_read", "grep_code", "dir_tree"]
    assert mod._role_spec("code_reviewer") is not None
    assert mod._role_spec("unknown") is None
