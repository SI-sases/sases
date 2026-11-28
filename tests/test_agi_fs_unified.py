def test_fs_unified_read_and_write(tmp_path, monkeypatch):
    from agi.tools import build_default_registry
    monkeypatch.setenv("SASES_FS_ROOT", str(tmp_path))
    monkeypatch.setenv("SASES_AGI_DB", str(tmp_path / "agi.db"))
    (tmp_path / "a.txt").write_text("hello", encoding="utf-8")
    reg = build_default_registry()
    assert reg.invoke("main", "fs", {"action": "read", "path": "a.txt"})["text"] == "hello"
    denied = reg.invoke("main", "fs", {"action": "write", "path": "b.txt", "content": "x"})
    assert denied["error"] == "approval_required"
    assert reg.invoke("main", "fs", {"action": "write", "path": "b.txt", "content": "x",
                                     "_approved": True})["ok"] is True
