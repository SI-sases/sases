"""Standard child-run evidence and deterministic quality scoring."""
from __future__ import annotations

SCHEMA_VERSION = 1


def build_evidence(*, child_run_id, role, task_type, status, success, duration_ms=0,
                   tool_calls=0, tool_errors=0, tokens=0, artifacts=None,
                   failure_type="", summary="", root_cause=""):
    return {
        "schema_version": SCHEMA_VERSION,
        "child_run_id": str(child_run_id),
        "role": str(role or ""),
        "task_type": str(task_type or "general"),
        "status": str(status or ""),
        "success": bool(success),
        "duration_ms": max(0, int(duration_ms or 0)),
        "tool_calls": max(0, int(tool_calls or 0)),
        "tool_errors": max(0, int(tool_errors or 0)),
        "tokens": max(0, int(tokens or 0)),
        "artifacts": list(artifacts or []),
        "failure_type": str(failure_type or ""),
        "summary": str(summary or ""),
        "root_cause": str(root_cause or ""),
    }


def score(ev):
    """0-100 deterministic score. No LLM, no self-modification."""
    s = 60 if ev.get("success") else 20
    calls, errors = int(ev.get("tool_calls") or 0), int(ev.get("tool_errors") or 0)
    if calls:
        s += round(20 * max(0.0, 1.0 - errors / calls))
    elif ev.get("success"):
        s += 10
    if ev.get("artifacts"):
        s += 10
    if ev.get("failure_type") in ("tool_policy", "schema_mismatch"):
        s -= 10
    if ev.get("status") in ("timeout", "failed"):
        s -= 5
    return max(0, min(100, s))


def aggregate(rows):
    """Group by role/task_type and return success rate and mean score."""
    groups = {}
    for ev in rows:
        key = (ev.get("role", ""), ev.get("task_type", "general"))
        g = groups.setdefault(key, {"role": key[0], "task_type": key[1], "count": 0,
                                    "success": 0, "score_sum": 0, "failures": {}})
        g["count"] += 1
        g["success"] += 1 if ev.get("success") else 0
        g["score_sum"] += score(ev)
        if not ev.get("success"):
            f = ev.get("failure_type") or "unknown"
            g["failures"][f] = g["failures"].get(f, 0) + 1
    out = []
    for g in groups.values():
        n = g["count"]
        out.append({"role": g["role"], "task_type": g["task_type"], "count": n,
                    "success_rate": round(g["success"] / n, 4),
                    "avg_score": round(g["score_sum"] / n, 2),
                    "failures": g["failures"]})
    return sorted(out, key=lambda x: (-x["count"], x["role"], x["task_type"]))


def suggest_actions(group, min_success=0.6, min_score=60):
    """Deterministic, non-executing suggestions for a grouped report."""
    out = []
    if group.get("success_rate", 0) < min_success:
        out.append({"action": "change_strategy", "reason": "low_success_rate",
                    "target": group.get("role", ""), "task_type": group.get("task_type", "general")})
    failures = group.get("failures") or {}
    if failures.get("tool_policy"):
        out.append({"action": "reduce_tool_permissions", "reason": "tool_policy_failures"})
    if failures.get("timeout"):
        out.append({"action": "increase_timeout_or_split_task", "reason": "timeouts"})
    if failures.get("schema_mismatch"):
        out.append({"action": "fix_contract", "reason": "schema_mismatch"})
    if group.get("avg_score", 0) < min_score:
        out.append({"action": "require_artifact_and_evidence", "reason": "low_avg_score"})
    return out
