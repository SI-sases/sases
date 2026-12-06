from core.services.chat_projection import project


def test_user_projection():
    out = project({"id": 1, "role": "user", "content": "hi"}, turn_id=9)
    assert out == [("user", {"turn_id": 9, "agent_message_id": 1, "content": "hi"})]


def test_tool_pair_projection():
    row = {"id": 2, "role": "assistant", "content": "",
           "tool_calls": '[{"id":"c1","function":{"name":"fs.read","arguments":"{}"}}]'}
    assert project(row, 9)[0][0] == "tool_call"
    assert project({"id": 3, "role": "tool", "content": "r",
                    "tool_call_id": "c1"}, 9)[0][0] == "tool_result"


def test_final_projection():
    out = project({"id": 4, "role": "assistant", "content": "done"}, 9)
    assert out[0][0] == "assistant_final"
    assert out[0][1]["content"] == "done"
