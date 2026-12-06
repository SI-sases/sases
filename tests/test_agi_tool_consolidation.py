from agi.tools import build_default_registry


def test_unified_deploy_and_skill_tools():
    reg = build_default_registry()
    main = {t.id for t in reg.for_profile("main")}
    assert {"deploy", "skill", "subagent"} <= main
    assert "deploy.stage" not in main
    assert "skill.list" not in main
    assert "subagent.spawn" not in main
    # Hidden aliases remain invokable for old callers.
    plan = reg.invoke("main", "deploy.stage", {"node_id": "local", "version": "next", "port": 8002})
    assert plan["dry_run"] is True
    assert reg.invoke("main", "deploy", {"action": "stage", "node_id": "local"}).get("dry_run") is True
    assert reg.invoke("main", "skill", {"action": "run", "name": "sases-control"})["ok"] is True
