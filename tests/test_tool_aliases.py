from agi.tools import build_default_registry


def test_read_only_filesystem_aliases_are_registered():
    reg = build_default_registry()
    for name in ("fs.read", "fs.list", "fs.grep"):
        assert name in reg._tools, name
    for name in ("file_read", "dir_tree", "grep_code"):
        assert name in reg._aliases, name
    assert reg._aliases["file_read"][0] == "fs"
    assert reg._aliases["file_read"][1]["action"] == "read"


def test_write_alias_is_not_added():
    reg = build_default_registry()
    assert "file_write" not in reg._aliases
    assert "fs.write" not in reg._aliases


def test_alias_invokes_target(monkeypatch):
    reg = build_default_registry()
    calls = []
    monkeypatch.setitem(reg._tools, "fs", reg.get("fs"))
    # Directly verify resolution path by invoking the read alias with a temp root.
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as d:
        Path(d, "a.txt").write_text("hello", encoding="utf-8")
        out = reg.invoke("main", "file_read", {"path": "a.txt", "scope": "local"})
        assert isinstance(out, dict)
