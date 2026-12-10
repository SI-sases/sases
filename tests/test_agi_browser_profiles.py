from agi.tools import build_default_registry


def test_browser_execution_is_shared_but_publishing_is_main_only():
    reg = build_default_registry()
    sub = {t.id for t in reg.for_profile("sub")}
    for tool in ("browser.act", "browser.snapshot"):
        assert tool in sub
    assert "browser.open" not in sub
    for tool in ("browser.bilibili_post", "browser.youtube_post",
                 "browser.douyin_post", "browser.reddit_post"):
        assert tool not in sub


def test_browser_act_dispatches(monkeypatch):
    from agi import tools
    calls = []
    monkeypatch.setattr(tools, "_browser", lambda args, action: calls.append((args, action)) or {"ok": True})
    reg = tools.build_default_registry()
    reg.invoke("sub", "browser.act", {"action": "click", "target": {"role": "button", "name": "Go"}})
    assert calls[0][1] == "click_target"
    reg.invoke("sub", "browser.act", {"action": "click", "x": 10, "y": 20})
    assert calls[1][1] == "click_at"


def test_platform_post_dispatches(monkeypatch):
    monkeypatch.setenv("SASES_HIGH_RISK_ALLOW_NO_INCIDENT", "1")
    from agi import tools
    calls = []
    from agi import adapters
    monkeypatch.setattr(adapters, "run", lambda platform, args: calls.append(platform) or {"ok": True})
    reg = tools.build_default_registry()
    reg.invoke("sub", "platform.post", {"platform": "youtube", "video": "x"})
    assert calls == ["youtube"]
    assert "browser.youtube_post" not in {t.id for t in reg.for_profile("main")}
