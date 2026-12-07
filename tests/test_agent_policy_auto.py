from core.services.agent_policy import _auto_approved, _is_note_path


def test_note_paths_auto_approved():
    assert _is_note_path("data/notes/e2e-note.md")
    assert _is_note_path("notes/today.md")
    assert _is_note_path("data/memo/2026-12-07.txt")
    assert _is_note_path("笔记/今日.md")
    assert _auto_approved(None, "file_write", {"file_path": "data/notes/a.md"}) is True


def test_normal_paths_not_auto_approved():
    assert not _is_note_path("core/services/agent_policy.py")
    assert not _is_note_path("data/e2e-timeout.txt")
    assert _auto_approved(None, "file_write", {"file_path": "core/x.py"}) is False
    assert _auto_approved(None, "delete_block", {"file_path": "data/notes/a.md"}) is False
    assert _auto_approved(None, "file_write", {"file_path": "core/notes/a.md"}) is False
    assert _auto_approved(None, "file_write", {"file_path": ".env"}) is False
