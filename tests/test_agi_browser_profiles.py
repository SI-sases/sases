from agi.tools import build_default_registry


def test_browser_execution_is_shared_but_publishing_is_main_only():
    reg = build_default_registry()
    sub = {t.id for t in reg.for_profile("sub")}
    for tool in ("browser.open", "browser.click", "browser.fill", "browser.upload",
                 "browser.visual_click", "browser.click_at", "browser.click_element"):
        assert tool in sub
    for tool in ("browser.bilibili_post", "browser.youtube_post",
                 "browser.douyin_post", "browser.reddit_post"):
        assert tool not in sub
