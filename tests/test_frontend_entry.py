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
