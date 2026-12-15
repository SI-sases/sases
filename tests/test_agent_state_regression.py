"""Regression coverage for long-context state and structured results."""
import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import core.db as db
from core.services import agent_compact, agent_memory, conversation_state
from core.services import ops_inspection_service, subagent_report_service, task_graph_service, todo_service


def _db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "state.db"))
    monkeypatch.setattr(db, "_INIT_DONE", False)
    db.init_db()


def test_long_conversation_keeps_summary_checkpoint_and_old_constraint(tmp_path, monkeypatch):
    _db(tmp_path, monkeypatch)
    with db.db_cursor(commit=True) as cur:
        for i in range(1, 501):
            cur.execute(
                "INSERT INTO agent_messages(conversation_id,run_id,seq,role,content,compacted,created_at) "
                "VALUES(1,?,?,?,?,?,datetime('now'))",
                (7 if i >= 491 else 0, i, "user" if i % 2 else "assistant",
                 "早期约束：必须保留端口 8123，不能删除备份" if i == 1 else f"message {i}",
                 1 if i < 491 else 0),
            )
        cur.execute("INSERT INTO agent_summary(conversation_id,covered_until_id,summary,created_at) "
                    "VALUES(1,490,'历史摘要：端口 8123 和备份约束',datetime('now'))")
        cur.execute("INSERT INTO agent_goals(user_id,conversation_id,goal,status) VALUES(7,1,'继续处理端口和备份','active')")
    todo_service.write(7, 1, 7, [{"content": "验证端口", "status": "in_progress"}])
    conversation_state.refresh(1, 0, summary="历史摘要：端口 8123 和备份约束", covered_until_message_id=490)
    assert agent_memory.search(1, "端口 备份", before_id=500)
    hist = agent_memory.history(1, run_id=7)
    text = "\n".join(str(m.get("content") or "") for m in hist)
    assert "历史摘要：端口 8123 和备份约束" in text
    assert "旧消息检索" in text
    assert "验证端口" in text
    assert len(hist) < 100


def test_compaction_prompt_merges_previous_summary(tmp_path, monkeypatch):
    _db(tmp_path, monkeypatch)
    monkeypatch.setenv("SASES_TOKEN_COMPACT", "0")
    with db.db_cursor(commit=True) as cur:
        for i in range(1, 51):
            cur.execute("INSERT INTO agent_messages(conversation_id,run_id,seq,role,content,created_at) "
                        "VALUES(1,0,?,'user',?,datetime('now'))", (i, f"message {i}"))
        cur.execute("INSERT INTO agent_summary(conversation_id,covered_until_id,summary,created_at) "
                    "VALUES(1,0,'prior summary keep port 8123',datetime('now'))")
    seen = {}
    async def fake(prompt, system_prompt, **kwargs):
        seen["prompt"] = prompt
        return "merged summary port 8123"
    from core.services.swarm import llm_parser
    monkeypatch.setattr(llm_parser, "_call_llm", fake)
    assert asyncio.run(agent_compact.maybe_compact(1, 7))
    assert "prior summary keep port 8123" in seen["prompt"]
    with db.db_cursor() as cur:
        row = cur.execute("SELECT summary FROM agent_summary WHERE conversation_id=1").fetchone()
    assert "port 8123" in row["summary"]


def test_admin_findings_produce_task_graph(tmp_path, monkeypatch):
    _db(tmp_path, monkeypatch)
    with db.db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO users(username,password_hash,is_admin) VALUES('admin','x',1)")
    ops_inspection_service.record_inspection([
        {"severity": "P1", "node": "hz", "category": "alerts", "message": "91 alerts", "fingerprint": "hz:alerts"}
    ])
    result = ops_inspection_service.sync_admin_tasks(1, 1, 0)
    assert result["added"] == 1
    tasks = task_graph_service.list_tasks(1, 0)
    assert tasks and tasks[0]["status"] == "pending"
    assert "91 alerts" in tasks[0]["title"]


def test_subagent_envelope_fields(tmp_path, monkeypatch):
    _db(tmp_path, monkeypatch)
    result = subagent_report_service.report(
        parent_run_id="1", subagent_run_id="2", agent_id="a", status="completed",
        summary="done", artifacts=["x"], evidence=["e"], next_actions=["n"], token_usage=12,
    )
    envelope = result["envelope"]
    assert envelope["status"] == "completed"
    assert envelope["artifacts"] == ["x"]
    assert envelope["evidence"] == ["e"]
    assert envelope["next_actions"] == ["n"]
    assert envelope["token_usage"] == 12


def test_state_survives_new_process(tmp_path, monkeypatch):
    _db(tmp_path, monkeypatch)
    with db.db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO agent_messages(conversation_id,run_id,seq,role,content,compacted,created_at) "
                    "VALUES(1,0,1,'user','persist me',1,datetime('now'))")
        cur.execute("INSERT INTO agent_messages(conversation_id,run_id,seq,role,content,compacted,created_at) "
                    "VALUES(1,7,2,'user','current task',0,datetime('now'))")
        cur.execute("INSERT INTO agent_summary(conversation_id,covered_until_id,summary,created_at) "
                    "VALUES(1,1,'persisted summary',datetime('now'))")
        cur.execute("INSERT INTO agent_goals(user_id,conversation_id,goal,status) VALUES(7,1,'persisted goal','active')")
    todo_service.write(7, 1, 7, [{"content": "persisted todo", "status": "pending"}])
    conversation_state.refresh(1, 0, summary="persisted summary", covered_until_message_id=1)
    env = dict(os.environ)
    env["SASES_DB_PATH"] = str(tmp_path / "state.db")
    env["PYTHONIOENCODING"] = "utf-8"
    code = ("import json; from core.services import agent_memory; "
            "print(json.dumps(agent_memory.history(1, run_id=7), ensure_ascii=False))")
    proc = subprocess.run([sys.executable, "-c", code], cwd=str(Path(__file__).resolve().parents[1]),
                          env=env, capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert proc.returncode == 0, proc.stderr
    rows = json.loads(proc.stdout)
    text = "\n".join(str(r.get("content") or "") for r in rows)
    assert "persisted summary" in text
    assert "persisted todo" in text
    assert "persisted goal" in text


def test_ops_findings_only_injected_for_admin(tmp_path, monkeypatch):
    _db(tmp_path, monkeypatch)
    with db.db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO users(username,password_hash,is_admin) VALUES('admin','x',1)")
        cur.execute("INSERT INTO users(username,password_hash,is_admin) VALUES('normal','x',0)")
    ops_inspection_service.record_inspection([
        {"severity": "P1", "node": "sz", "category": "host_access", "message": "Permission denied",
         "fingerprint": "sz:access"}
    ])
    admin_text = "\n".join(str(m.get("content") or "") for m in agent_memory.history(1, user_id=1))
    user_text = "\n".join(str(m.get("content") or "") for m in agent_memory.history(1, user_id=2))
    assert "未关闭巡检问题" in admin_text
    assert "Permission denied" in admin_text
    assert "未关闭巡检问题" not in user_text
