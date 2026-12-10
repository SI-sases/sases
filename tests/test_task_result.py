from core.services.task_result import TaskResult, classify, retryable
from core.services import incident_service


def test_classify_permission_and_retryable():
    assert classify("failed", "401 unauthorized") == "E_PERMISSION"
    assert retryable("E_PERMISSION") is False
    assert classify("failed", "timeout") == "E_TIMEOUT"
    assert retryable("E_TIMEOUT") is True


def test_task_result_shape():
    r = TaskResult(task_id="t1", agent_id="child", status="failed",
                   error_code="E_TOOL", retryable=True, evidence="x")
    d = r.as_dict()
    assert d["task_id"] == "t1"
    assert d["error_code"] == "E_TOOL"
    assert d["retryable"] is True


def test_incident_roundtrip():
    rid = "test-parent-" + __import__("uuid").uuid4().hex
    iid = incident_service.record(parent_run_id=rid, child_run_id="c1",
                                  agent_id="child", error_code="E_CONTEXT",
                                  evidence="missing repo path", retryable=True)
    assert iid > 0
    rows = incident_service.list_for_parent(rid)
    assert rows and rows[0]["error_code"] == "E_CONTEXT"
