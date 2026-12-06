from agi.gui.ground import find_editable
from agi.gui.scene import Element, Scene
from agi.gui.verify import verify_text


def _scene(value="", focused=False):
    return Scene("Any Window", (0, 0, 100, 100), [
        Element("e0", "button", "确定", (0, 0, 20, 20)),
        Element("e1", "edit", "打开(O)", (10, 10, 50, 20), value, True, focused),
    ])


def test_find_editable_by_hint():
    target = find_editable(_scene(), "打开")
    assert target and target.eid == "e1"


def test_verify_text_received():
    result = verify_text(_scene("powershell"), Element("e1", "edit", "打开(O)", (10, 10, 50, 20)), "powershell")
    assert result["ok"] is True


def test_verify_text_wrong_target():
    result = verify_text(_scene("", True), Element("e1", "edit", "打开(O)", (10, 10, 50, 20)), "powershell")
    assert result["ok"] is False and result["status"] == "input_not_received"


def test_ocr_find_text():
    from agi.gui.ocr import TextBox
    from agi.gui.visual import find_text
    boxes = [TextBox("确定", (0, 0, 20, 20), 0.9), TextBox("打开(O)", (10, 10, 50, 20), 0.9)]
    assert find_text(boxes, "打开").text == "打开(O)"
    assert find_text(boxes, "取消") is None


def test_ocr_input_point_inside_window():
    from agi.gui.ocr import TextBox
    from agi.gui.visual import input_point
    px, py = input_point(TextBox("打开", (10, 10, 40, 20), 0.9), (0, 0, 300, 200))
    assert 0 <= px < 300 and 0 <= py < 200
