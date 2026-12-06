from agi.tools import build_default_registry


def test_task_mcp_support_are_unified():
    reg = build_default_registry()
    main = {t.id for t in reg.for_profile("main")}
    sub = {t.id for t in reg.for_profile("sub")}
    assert {"task", "mcp", "support"} <= main
    assert {"task", "support"} <= sub
    assert "task.list" not in main
    assert "mcp.servers" not in main
    assert "support.classify" not in main
    # Hidden aliases still invoke old callers.
    assert reg.invoke("main", "support.classify", {"query": "refund"}).get("category")
