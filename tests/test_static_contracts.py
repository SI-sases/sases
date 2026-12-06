from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_group_red_packet_loader_is_defined():
    text = (ROOT / "static" / "groups.html").read_text(encoding="utf-8")
    mod = ROOT / "static" / "modules" / "mobile_groups.js"
    if mod.exists():
        text += mod.read_text(encoding="utf-8")
    if "loadRedPackets()" in text:
        assert "function loadRedPackets" in text, (
            "groups.html calls loadRedPackets() but never defines it"
        )


def test_group_open_does_not_swallow_missing_functions():
    text = (ROOT / "static" / "groups.html").read_text(encoding="utf-8")
    mod = ROOT / "static" / "modules" / "mobile_groups.js"
    if mod.exists():
        text += mod.read_text(encoding="utf-8")
    assert "loadRedPackets()" not in text.split("async function openG", 1)[1].split("function paint", 1)[0] or (
        "function loadRedPackets" in text
    )


def test_group_task_detail_has_handler():
    text = (ROOT / "static" / "groups.html").read_text(encoding="utf-8")
    if 'class="taskDetail"' in text:
        assert "addEventListener('click'" in text and ".taskDetail" in text, (
            "groups.html renders task detail buttons but has no delegated handler"
        )
