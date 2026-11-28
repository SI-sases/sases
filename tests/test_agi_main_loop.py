from agi import main_loop
from agi.tools import ToolRegistry, ToolSpec


def test_main_loop_executes_read_only_steps(monkeypatch):
    reg = ToolRegistry()
    reg.register(ToolSpec("fs.read", lambda a: {"ok": True, "value": 1}, "read",
                          frozenset({"main", "main_supervisor"})))
    monkeypatch.setattr(main_loop, "plan", lambda *a, **k: {
        "mode": "test", "steps": [{"tool": "fs.read", "args": {}}]})
    out = main_loop.run("read", reg)
    assert out["ok"] is True
    assert out["steps"][0]["tool"] == "fs.read"
    assert "只读" in main_loop.markdown(out)


def test_main_loop_step_mode():
    from agi.tools import ToolRegistry, ToolSpec
    reg = ToolRegistry(); seen = []
    reg.register(ToolSpec("fs.read", lambda a: {"ok": True}, "read", frozenset({"main", "main_supervisor"})))
    def decide(goal, trace, registry):
        seen.append(len(trace))
        if trace: return {"ok": True, "done": True}
        return {"ok": True, "done": False, "tool": "fs.read", "args": {}}
    out = main_loop.run("x", reg, decide=decide)
    assert out["ok"] is True and len(out["steps"]) == 1
    assert seen == [0, 1]
