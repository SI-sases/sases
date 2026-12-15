from core.services import node_graph_service


def _official(_uid):
    return {"scope": "official", "owner_sases_id": "", "title": "test"}


def test_graph_versions_and_restore(tmp_path, monkeypatch):
    import core.db as db
    from core.services import node_catalog_service
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "graph.db"))
    monkeypatch.setattr(db, "_INIT_DONE", False)
    db.init_db()
    monkeypatch.setattr(node_catalog_service, "get_node", _official)
    graph = node_graph_service.create_graph("owner1", "g", "", {"nodes": [], "edges": []})
    uid = graph["graph_uid"]
    assert graph["version"] == 1
    assert [v["version"] for v in node_graph_service.list_versions("owner1", uid)] == [1]
    node_graph_service.update_graph("owner1", uid, {
        "graph": {"nodes": [{"id": "n1", "node_type": "si.media.audio.load", "x": 0, "y": 0}], "edges": []},
    })
    assert [v["version"] for v in node_graph_service.list_versions("owner1", uid)] == [2, 1]
    node_graph_service.apply_patch("owner1", uid, 2, [{"op": "move", "id": "n1", "x": 10, "y": 20}])
    assert [v["version"] for v in node_graph_service.list_versions("owner1", uid)] == [3, 2, 1]
    restored = node_graph_service.restore_version("owner1", uid, 1)
    assert restored["version"] == 4
    assert node_graph_service.get_version("owner1", uid, 1)["graph"]["nodes"] == []
    assert len(node_graph_service.list_versions("owner1", uid)) == 4
