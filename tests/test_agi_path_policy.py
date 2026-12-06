import os
from pathlib import Path

import pytest

from agi.path_policy import check


def test_inside_root(tmp_path, monkeypatch):
    monkeypatch.setenv("SASES_FS_ROOT", str(tmp_path))
    assert check("a.txt") == (tmp_path / "a.txt").resolve()


def test_parent_escape(tmp_path, monkeypatch):
    monkeypatch.setenv("SASES_FS_ROOT", str(tmp_path / "root"))
    with pytest.raises(PermissionError):
        check("../secret.txt")


def test_absolute_outside(tmp_path, monkeypatch):
    monkeypatch.setenv("SASES_FS_ROOT", str(tmp_path / "root"))
    with pytest.raises(PermissionError):
        check(str(tmp_path / "outside.txt"))


def test_fs_read_rejects_escape(tmp_path, monkeypatch):
    from agi import fs_tools
    monkeypatch.setenv("SASES_FS_ROOT", str(tmp_path / "root"))
    (tmp_path / "outside.txt").write_text("secret", encoding="utf-8")
    out = fs_tools.read_file({"path": str(tmp_path / "outside.txt")})
    assert out["ok"] is False
    assert "escapes SASES_FS_ROOT" in out["error"]
