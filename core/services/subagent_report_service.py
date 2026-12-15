"""Reliable sub-AGI completion/failure reporting to the main AGI."""
from __future__ import annotations

import os
import time
from pathlib import Path
from core.db import db_cursor

TOKEN_FILE = Path("data/agi.fleet.token")


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS subagent_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT NOT NULL UNIQUE,
                parent_run_id TEXT,
                subagent_run_id TEXT,
                agent_id TEXT,
                status TEXT NOT NULL,
                summary TEXT,
                error TEXT,
                correlation_id TEXT,
                created_at TEXT NOT NULL,
                delivered_at TEXT,
                artifacts_json TEXT,
                evidence_json TEXT,
                next_actions_json TEXT,
                token_usage INTEGER DEFAULT 0
            )
            """
        )
        cols = {r[1] for r in cur.execute("PRAGMA table_info(subagent_reports)").fetchall()}
        for name, typ in (("artifacts_json", "TEXT"), ("evidence_json", "TEXT"),
                          ("next_actions_json", "TEXT"), ("token_usage", "INTEGER DEFAULT 0")):
            if name not in cols:
                cur.execute("ALTER TABLE subagent_reports ADD COLUMN " + name + " " + typ)




def _deliver_to_parent(run_id, agent_id, status, summary, error):
    if not run_id:
        return False
    try:
        run_id = int(run_id)
    except Exception:
        return False
    text = str(summary or error or "")
    if not text:
        return False
    content = ("[子 AGI 汇报] " + str(agent_id or "subagent") + " " + str(status) + "\n" + text)[:4000]
    delivered = False
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT conversation_id,user_id FROM supervisor_runs WHERE id=?", (run_id,))
        row = cur.fetchone()
        if not row:
            return False
        cid = row["conversation_id"] if isinstance(row, dict) else row[0]
        uid = row["user_id"] if isinstance(row, dict) else row[1]
        if not cid:
            return False
        cur.execute("INSERT INTO messages(conversation_id,sender,content) VALUES(?,?,?)",
                    (int(cid), "assistant", content))
        cur.execute("UPDATE subagent_reports SET delivered_at=? WHERE parent_run_id=? AND delivered_at IS NULL",
                    (_now(), str(run_id)))
        delivered = True
    if delivered and uid:
        try:
            import asyncio
            from ..broadcast.ws_hub import broadcast_to_user
            asyncio.get_running_loop().create_task(broadcast_to_user(int(uid), {
                "type": "sases_new_message", "conversation_id": int(cid),
                "sender": "assistant", "content": content,
            }))
        except Exception:
            pass
    return delivered


def envelope(status="completed", summary="", error="", artifacts=None, evidence=None,
             next_actions=None, token_usage=0) -> dict:
    return {
        "status": str(status or "completed"),
        "summary": str(summary or "")[:4000],
        "artifacts": list(artifacts or []),
        "evidence": list(evidence or []),
        "errors": [str(error)] if error else [],
        "next_actions": list(next_actions or []),
        "token_usage": int(token_usage or 0),
    }


def report(parent_run_id="", subagent_run_id="", agent_id="", status="completed",
           summary="", error="", correlation_id="", artifacts=None, evidence=None,
           next_actions=None, token_usage=0) -> dict:
    ensure_schema()
    event_id = "sub-" + str(subagent_run_id or parent_run_id or int(time.time() * 1000)) + "-" + str(int(time.time() * 1000) % 100000)
    import json as _json
    env = envelope(status, summary, error, artifacts, evidence, next_actions, token_usage)
    payload = {
        "message": ("[subagent] " + str(agent_id or "") + " " + str(status) + ": " + str(summary or error or ""))[:500],
        "severity": "high" if status in ("failed", "blocked") else "info",
        "correlation_id": str(correlation_id or subagent_run_id or parent_run_id),
        "envelope": env,
    }
    with db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO subagent_reports(event_id,parent_run_id,subagent_run_id,agent_id,status,summary,error,correlation_id,created_at, "
            "artifacts_json,evidence_json,next_actions_json,token_usage) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (event_id, str(parent_run_id or ""), str(subagent_run_id or ""), str(agent_id or ""),
             str(status), str(summary or "")[:4000], str(error or "")[:2000],
             str(correlation_id or ""), _now(),
             _json.dumps(env["artifacts"], ensure_ascii=False), _json.dumps(env["evidence"], ensure_ascii=False),
             _json.dumps(env["next_actions"], ensure_ascii=False), env["token_usage"]),
        )
    incident_id = 0
    error_code = ""
    if str(status) in ("failed", "blocked"):
        try:
            from .task_result import classify, retryable
            from . import incident_service
            error_code = classify(str(status), str(error or ""), str(summary or ""))
            incident_id = incident_service.record(
                parent_run_id=parent_run_id, child_run_id=subagent_run_id,
                agent_id=agent_id, status=status, error_code=error_code,
                retryable=retryable(error_code), evidence=str(error or summary or "")[:2000],
                suggested_action="主 AGI 先补上下文/换工具重试；仍失败再交优化者",
            )
        except Exception as exc:
            print("[subagent-report] incident failed: " + str(exc))
    if str(status) in ("failed", "blocked"):
        try:
            from . import feedback_inbox_service
            feedback_inbox_service.add(
                conversation_id=None, source="subagent", severity="P1",
                title="子 AGI " + str(agent_id or "subagent") + " " + str(status),
                body=str(error or summary or "")[:2000],
                dedupe_key="subagent:" + str(event_id),
            )
        except Exception as exc:
            print("[subagent-report] inbox failed: " + str(exc))
        try:
            from . import agent_feedback_service
            agent_feedback_service.record(
                run_id=str(parent_run_id or ""), child_run_id=str(subagent_run_id or ""),
                role=str(agent_id or "subagent"),
                failure_type=agent_feedback_service.classify(error or summary),
                severity="P1", evidence={"error": str(error or "")[:1000]},
                root_cause=str(error or "")[:1000],
                proposal="检查子 AGI 工具/上下文后重试，必要时由主 AGI 接管",
            )
        except Exception as exc:
            print("[subagent-report] agent_feedback failed: " + str(exc))
    # Sub-AGI reports are internal. They must not be injected into the
    # customer's chat as "[子 AGI 汇报]"; failures go to feedback_inbox and
    # the main AGI reads them from there.
    try:
        from .agent_evidence import build_evidence
        from .agent_evidence_store import save
        save(build_evidence(
            child_run_id=str(subagent_run_id or event_id),
            role=str(agent_id or "subagent"),
            task_type="subagent",
            status=str(status),
            success=str(status) == "completed",
            failure_type="" if str(status) == "completed" else str(status),
            summary=str(summary or error or "")[:200],
        ))
    except Exception as exc:
        print("[subagent-report] evidence save failed: " + str(exc))
    server = str(os.environ.get("SASES_AGI_URL") or "http://10.0.0.3:8099").rstrip("/")
    token = str(os.environ.get("SASES_AGI_TOKEN") or "").strip()
    if not token:
        try:
            token = TOKEN_FILE.read_text(encoding="utf-8").strip()
        except Exception:
            token = ""
    queued = False
    if server and token:
        try:
            from .outbox import outbox_service
            outbox_service.enqueue(
                server + "/feedback/report", payload,
                {"Content-Type": "application/json", "X-SASES-AGI-Token": token},
            )
            queued = True
        except Exception as exc:
            print("[subagent-report] enqueue failed: " + str(exc))
    return {"ok": True, "event_id": event_id, "queued": queued,
            "incident_id": incident_id, "error_code": error_code, "envelope": env}
