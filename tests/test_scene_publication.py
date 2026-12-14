import json
import sqlite3

import core.db as db
from core.services import node_workspace_service, scene_object_service


def test_scene_objects_hide_draft_graphs(tmp_path, monkeypatch):
    path = str(tmp_path / "scene.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE node_graphs(
            owner_sases_id TEXT NOT NULL,
            graph_uid TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft',
            UNIQUE(owner_sases_id, graph_uid)
        );
    """)
    conn.close()
    scene_object_service.ensure_schema()
    with db.db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO node_graphs(owner_sases_id,graph_uid,status) VALUES(?,?,?)",
                    ("sases_owner", "draft-graph", "draft"))
        cur.execute("INSERT INTO node_graphs(owner_sases_id,graph_uid,status) VALUES(?,?,?)",
                    ("sases_owner", "published-graph", "published"))
        cur.execute("INSERT INTO scene_objects(owner_sases_id,graph_uid,node_id,node_uid,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                    ("sases_owner", "draft-graph", "n1", "si.test", "now", "now"))
        cur.execute("INSERT INTO scene_objects(owner_sases_id,graph_uid,node_id,node_uid,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                    ("sases_owner", "published-graph", "n2", "si.test", "now", "now"))

    visible = scene_object_service.list_objects("sases_owner")
    assert [x["graph_uid"] for x in visible] == ["published-graph"]
    editor = scene_object_service.list_objects("sases_owner", include_unpublished=True)
    assert {x["graph_uid"] for x in editor} == {"draft-graph", "published-graph"}


def test_published_snapshot_is_read_from_immutable_file(tmp_path, monkeypatch):
    monkeypatch.setenv("SASES_NODE_WORKSPACE", str(tmp_path / "workspace"))
    published = tmp_path / "workspace" / "sases_owner" / "published"
    published.mkdir(parents=True)
    (published / "g1.v1.graph.json").write_text(
        json.dumps({"graph": {"nodes": [{"id": "n1"}], "edges": []}, "version": 1}),
        encoding="utf-8",
    )
    snapshot = node_workspace_service._published_snapshot("sases_owner", "g1", 1)
    assert snapshot == {"nodes": [{"id": "n1"}], "edges": []}
    assert node_workspace_service._published_snapshot("sases_owner", "g1", 2) is None
