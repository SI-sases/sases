from core.services.message.direct_channel import local_path_intent


def test_url_is_not_local_path():
    assert local_path_intent("打开 https://platform.deepseek.com/") is None


def test_windows_path_still_detected():
    out = local_path_intent(r"读一下 C:\\Users\\xiaomai\\sases\\AGENTS.md")
    assert out and out["tool"] == "file_read"
