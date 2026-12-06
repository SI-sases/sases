from core.services.agent_evidence import build_evidence, score, aggregate, suggest_actions


def test_success_scores_higher():
    ok = build_evidence(child_run_id="1", role="coder", task_type="bugfix",
                        status="done", success=True, tool_calls=4, tool_errors=0,
                        artifacts=["a"])
    bad = build_evidence(child_run_id="2", role="coder", task_type="bugfix",
                         status="failed", success=False, tool_calls=4, tool_errors=3,
                         failure_type="timeout")
    assert score(ok) > score(bad)


def test_aggregate():
    rows = [
        build_evidence(child_run_id="1", role="coder", task_type="bugfix", status="done", success=True),
        build_evidence(child_run_id="2", role="coder", task_type="bugfix", status="failed", success=False,
                       failure_type="timeout"),
    ]
    out = aggregate(rows)
    assert out[0]["count"] == 2
    assert out[0]["success_rate"] == 0.5
    assert out[0]["failures"]["timeout"] == 1


def test_suggest_actions():
    rows = [
        build_evidence(child_run_id="1", role="coder", task_type="bugfix", status="failed", success=False,
                       tool_calls=4, tool_errors=4, failure_type="tool_policy"),
    ]
    group = aggregate(rows)[0]
    acts = suggest_actions(group)
    names = {a["action"] for a in acts}
    assert "reduce_tool_permissions" in names
    assert "change_strategy" in names
