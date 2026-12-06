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
                delivered_at TEXT
            )
            """
        )


def report(parent_run_id="", subagent_run_id="", agent_id="", status="completed",
           summary="", error="", correlation_id="") -> dict:
    ensure_schema()
    event_id = "sub-" + str(subagent_run_id or parent_run_id or int(time.time() * 1000)) + "-" + str(int(time.time() * 1000) % 100000)
    payload = {
        "message": ("[subagent] " + str(agent_id or "") + " " + str(status) + ": " + str(summary or error or ""))[:500],
        "severity": "high" if status in ("failed", "blocked") else "info",
        "correlation_id": str(correlation_id or subagent_run_id or parent_run_id),
    }
    with db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO subagent_reports(event_id,parent_run_id,subagent_run_id,agent_id,status,summary,error,correlation_id,created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (event_id, str(parent_run_id or ""), str(subagent_run_id or ""), str(agent_id or ""),
             str(status), str(summary or "")[:4000], str(error or "")[:2000],
             str(correlation_id or ""), _now()),
        )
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
    return {"ok": True, "event_id": event_id, "queued": queued}
