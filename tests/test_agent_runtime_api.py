import sqlite3

import core.db as db
from core.api_routes import agent_runtime_routes as routes


def _setup(path):
    conn = sqlite3.connect(path)
    conn.executescript("""
    CREATE TABLE agent_artifacts(id INTEGER PRIMARY KEY, run_id INTEGER, kind TEXT, path TEXT, content TEXT, created_at TEXT);
    CREATE TABLE conversations(id INTEGER PRIMARY KEY, user_id INTEGER);
    CREATE TABLE supervisor_runs(id INTEGER PRIMARY KEY, user_id INTEGER, conversation_id INTEGER,
      supervisor_id TEXT, goal TEXT, status TEXT, current_round INTEGER, max_rounds INTEGER,
      credits_used INTEGER, history TEXT, created_at TEXT, finished_at TEXT, task_type TEXT,
      parent_run_id INTEGER, root_run_id INTEGER, role TEXT, depth INTEGER, result TEXT,
      cancel_requested INTEGER DEFAULT 0);
    """)
    conn.commit(); conn.close()


def test_run_and_children(tmp_path, monkeypatch):
    path = str(tmp_path / "api.db"); monkeypatch.setattr(db, "DB_PATH", path); _setup(path)
    conn = sqlite3.connect(path)
    conn.execute("INSERT INTO conversations(id,user_id) VALUES(1,1)")
    conn.execute("INSERT INTO supervisor_runs(id,user_id,conversation_id,goal,status,role,depth) VALUES(1,1,1,'root','completed','root',0)")
    conn.execute("INSERT INTO conversations(id,user_id) VALUES(2,1)")
    conn.execute("INSERT INTO supervisor_runs(id,user_id,conversation_id,goal,status,role,depth,parent_run_id,root_run_id,result) VALUES(2,1,2,'child','completed','child',1,1,1,'{\"summary\":\"ok\"}')")
    conn.commit(); conn.close()
    assert routes.get_run(1, 1)["role"] == "root"
    assert routes.children(1, 1)["children"][0]["id"] == 2


    assert routes.conversation_children(1, 1)["children"][0]["id"] == 2


    conn = sqlite3.connect(path)
    conn.execute("INSERT INTO agent_artifacts(id,run_id,kind,path) VALUES(1,2,'report','data/subagent/2.md')")
    conn.commit(); conn.close()
    assert routes.artifacts(2, 1)["artifacts"][0]["kind"] == "report"


    assert routes.artifact_content(2, 1, 1)["kind"] == "report"
