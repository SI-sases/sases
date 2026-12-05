from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "static"


def test_login_has_desktop_and_mobile_entries():
    text = (ROOT / "login.html").read_text(encoding="utf-8")
    assert "/static/app.html" in text
    assert "/static/app_shell.html" in text
    assert "localStorage" in text and "sessionStorage" in text


def test_app_html_uses_built_bundle():
    text = (ROOT / "app.html").read_text(encoding="utf-8")
    assert "dist/app.min.js" in text


def test_mobile_transfer_is_extracted():
    shell = (ROOT / "app_shell.html").read_text(encoding="utf-8")
    assert "mobile_transfer.js" in shell
    assert (ROOT / "modules" / "mobile_transfer.js").exists()


def test_friends_page_is_extracted():
    page = (ROOT / "friends.html").read_text(encoding="utf-8")
    assert "mobile_friends.js" in page
    assert (ROOT / "modules" / "mobile_friends.js").exists()


def test_groups_page_is_extracted():
    page = (ROOT / "groups.html").read_text(encoding="utf-8")
    assert "mobile_groups.js" in page
    assert (ROOT / "modules" / "mobile_groups.js").exists()


def test_mobile_conversations_are_extracted():
    shell = (ROOT / "app_shell.html").read_text(encoding="utf-8")
    assert "mobile_messages.js" in shell
    assert (ROOT / "modules" / "mobile_messages.js").exists()


def test_capability_settings_stay_in_app_modal():
    page = (ROOT / "app.html").read_text(encoding="utf-8")
    assert "cap-modal" in page
    assert "openCapabilitySettings" in page
    assert "capabilities.html?embed=1" in page


def test_index_capability_settings_stay_in_app():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    assert "cap-modal" in page
    assert "openCapabilitySettings" in page
    assert "location.href='/static/capabilities.html'" not in page


def test_personality_capsule_is_wired():
    main = (ROOT / "modules" / "main.js").read_text(encoding="utf-8")
    pill = (ROOT / "modules" / "api_pill.js").read_text(encoding="utf-8")
    assert "api_pill.js" in main
    assert "personality-pill" in pill
    assert "openPersonalityPanel" in pill
