"""Shadow A/B experiments for child-agent strategy changes."""
from __future__ import annotations

import hashlib

from ..db import db_cursor


def create_experiment(role, task_type, control_prompt, candidate_prompt):
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO agent_experiments(role,task_type,control_prompt,candidate_prompt,status)"
                    " VALUES (?,?,?,?, 'running')",
                    (role, task_type or "general", control_prompt, candidate_prompt))
        return cur.lastrowid


def list_experiments(status=None, limit=100):
    sql = "SELECT * FROM agent_experiments"
    args = []
    if status:
        sql += " WHERE status=?"
        args.append(status)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(max(1, min(int(limit), 500)))
    with db_cursor() as cur:
        cur.execute(sql, args)
        return [dict(r) for r in cur.fetchall()]


def stop_experiment(experiment_id):
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE agent_experiments SET status='stopped', stopped_at=CURRENT_TIMESTAMP WHERE id=? AND status='running'",
                    (int(experiment_id),))
        return cur.rowcount > 0


def choose_arm(experiment_id, subject):
    """Stable 50/50 assignment; same subject always gets the same arm."""
    h = hashlib.sha256(f"{experiment_id}:{subject}".encode("utf-8")).hexdigest()
    return "candidate" if int(h[:8], 16) % 2 else "control"


def record_run(experiment_id, arm, run_id, success, score, tokens=0, duration_ms=0):
    if arm not in ("control", "candidate"):
        raise ValueError("arm must be control or candidate")
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO agent_experiment_runs(experiment_id,arm,run_id,success,score,tokens,duration_ms)"
                    " VALUES (?,?,?,?,?,?,?)",
                    (int(experiment_id), arm, run_id, 1 if success else 0,
                     int(score or 0), int(tokens or 0), int(duration_ms or 0)))
        return cur.lastrowid


def report(experiment_id):
    arms = {}
    with db_cursor() as cur:
        cur.execute("SELECT * FROM agent_experiment_runs WHERE experiment_id=?", (int(experiment_id),))
        for r in cur.fetchall():
            row = dict(r)
            a = arms.setdefault(row["arm"], {"arm": row["arm"], "count": 0, "success": 0,
                                             "score_sum": 0, "tokens": 0, "duration_ms": 0})
            a["count"] += 1
            a["success"] += 1 if row["success"] else 0
            a["score_sum"] += int(row["score"] or 0)
            a["tokens"] += int(row["tokens"] or 0)
            a["duration_ms"] += int(row["duration_ms"] or 0)
    out = []
    for a in arms.values():
        n = a["count"]
        out.append({"arm": a["arm"], "count": n,
                    "success_rate": round(a["success"] / n, 4) if n else 0,
                    "avg_score": round(a["score_sum"] / n, 2) if n else 0,
                    "avg_tokens": round(a["tokens"] / n, 2) if n else 0,
                    "avg_duration_ms": round(a["duration_ms"] / n, 2) if n else 0})
    return sorted(out, key=lambda x: x["arm"])


def verdict(experiment_id, min_samples=30, min_lift=0.1, max_cost=1.2):
    """Deterministic guardrail result; never promotes by itself."""
    rep = {r["arm"]: r for r in report(experiment_id)}
    c, k = rep.get("control"), rep.get("candidate")
    if not c or not k or c["count"] < min_samples or k["count"] < min_samples:
        return {"decision": "hold", "reason": "insufficient_samples"}
    if k["success_rate"] < c["success_rate"] + min_lift:
        return {"decision": "hold", "reason": "no_success_lift"}
    if c["avg_tokens"] and k["avg_tokens"] > c["avg_tokens"] * max_cost:
        return {"decision": "hold", "reason": "cost_over_limit"}
    return {"decision": "promote_candidate", "reason": "guardrails_passed"}
