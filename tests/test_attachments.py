import base64
from pathlib import Path

from core.services.message import attachments


def _fake_root(tmp_path):
    root = tmp_path / "root"
    (root / "uploads").mkdir(parents=True)
    fake_module = root / "core" / "services" / "message" / "attachments.py"
    fake_module.parent.mkdir(parents=True)
    fake_module.write_text("", encoding="utf-8")
    return root, fake_module


def test_image_data_uri_from_stored_message(tmp_path, monkeypatch):
    root, fake_module = _fake_root(tmp_path)
    raw = b"\x89PNG\r\n\x1a\n" + b"test"
    (root / "uploads" / "x.png").write_bytes(raw)
    monkeypatch.setattr(attachments, "__file__", str(fake_module))
    uri = attachments.image_data_uri("[IMAGE]:/uploads/x.png")
    assert uri.startswith("data:image/png;base64,")
    assert base64.b64decode(uri.split(",", 1)[1]) == raw


def test_image_data_uri_missing_returns_empty(tmp_path, monkeypatch):
    root, fake_module = _fake_root(tmp_path)
    monkeypatch.setattr(attachments, "__file__", str(fake_module))
    assert attachments.image_data_uri("[IMAGE]:/uploads/missing.png") == ""
