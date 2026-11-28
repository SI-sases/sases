import pytest

from agi.tools import build_default_registry


def test_main_supervisor_has_no_execution_tools():
    reg = build_default_registry()
    sup = {t.id for t in reg.for_profile("main_supervisor")}
    assert "fs" in sup
    assert "browser.snapshot" in sup
    assert "browser.click" not in sup
    assert "fs.write" not in sup
    assert "browser.bilibili_post" not in sup
    assert reg.invoke("main_supervisor", "fs", {"action": "read", "path": "README.md"})["ok"] is True
    with pytest.raises(PermissionError):
        reg.invoke("main_supervisor", "browser.click", {})
