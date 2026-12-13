from core.services.chat_envelope_service import normalize


def test_normalize_basic():
    env = normalize("user", "hello", [{"file_id": "f1", "url": "/u/f1", "name": "a.png"}],
                    [{"id": "n1", "type": "si.task", "title": "任务"}], "m1")
    assert env["role"] == "user"
    assert env["content"] == "hello"
    assert env["attachments"][0]["file_id"] == "f1"
    assert env["references"][0]["type"] == "si.task"
    assert env["agent_id"] == "m1"


def test_normalize_invalid_role():
    assert normalize("hacker", "x")["role"] == "user"


def test_normalize_caps_lists():
    env = normalize("user", "x", [{"file_id": str(i)} for i in range(50)], [{"id": str(i)} for i in range(50)])
    assert len(env["attachments"]) == 20
    assert len(env["references"]) == 20


def test_normalize_bad_items_skipped():
    env = normalize("assistant", "x", ["bad", None], [None, 1])
    assert env["attachments"] == []
    assert env["references"] == []
