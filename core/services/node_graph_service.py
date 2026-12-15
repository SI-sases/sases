"""Node graph storage and validation."""
from __future__ import annotations

import json
import secrets
import time

from core.db import db_cursor, _ensure_column
from core.services import node_catalog_service


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS node_graphs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                graph_uid TEXT UNIQUE NOT NULL,
                owner_sases_id TEXT NOT NULL,
                name TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'draft',
                graph_json TEXT NOT NULL DEFAULT '{}',
                version INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        _ensure_column(cur, "node_graphs", "conversation_id", "INTEGER")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS node_graph_versions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                graph_uid TEXT NOT NULL,
                owner_sases_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                name TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'draft',
                graph_json TEXT NOT NULL DEFAULT '{}',
                source TEXT NOT NULL DEFAULT '',
                label TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                UNIQUE (graph_uid, version)
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_node_graph_versions_graph ON node_graph_versions(graph_uid, version)")
        cur.execute("SELECT graph_uid, owner_sases_id, name, description, status, graph_json, version, updated_at FROM node_graphs")
        for row in cur.fetchall():
            cur.execute(
                "INSERT OR IGNORE INTO node_graph_versions(graph_uid, owner_sases_id, version, name, description, status, graph_json, source, label, created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (row["graph_uid"], row["owner_sases_id"], int(row["version"] or 1), row["name"] or "",
                 row["description"] or "", row["status"] or "draft", row["graph_json"] or "{}", "legacy", "", row["updated_at"] or _now()),
            )


def _row(r) -> dict:
    d = dict(r)
    try:
        d["graph"] = json.loads(d.pop("graph_json", "{}") or "{}")
    except Exception:
        d["graph"] = {}
    return d


def _snapshot(cur, owner_sases_id, graph_uid, version, name, description, status, graph_json, source="", label=""):
    cur.execute(
        "INSERT OR IGNORE INTO node_graph_versions(graph_uid, owner_sases_id, version, name, description, status, graph_json, source, label, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        (graph_uid, owner_sases_id, int(version), name or "", description or "", status or "draft",
         graph_json or "{}", source or "", label or "", _now()),
    )


def _snapshot_current(owner_sases_id, graph_uid, source="", label=""):
    # Callers have already ensured the schema. Read the committed graph directly so
    # ensure_schema's legacy backfill cannot pre-empt this explicit snapshot.
    with db_cursor() as cur:
        row = cur.execute(
            "SELECT name,description,status,graph_json,version FROM node_graphs WHERE graph_uid=? AND owner_sases_id=?",
            (graph_uid, owner_sases_id),
        ).fetchone()
    if not row:
        return
    with db_cursor(commit=True) as cur:
        _snapshot(cur, owner_sases_id, graph_uid, int(row["version"] or 1), row["name"] or "",
                  row["description"] or "", row["status"] or "draft", row["graph_json"] or "{}", source, label)


PORT_TYPES = {
    "si.media.audio.load": {"in": [], "out": ["audio"]},
    "si.media.audio.trim": {"in": ["audio"], "out": ["audio"]},
    "si.media.video.load": {"in": [], "out": ["video"]},
    "si.media.video.export": {"in": ["video"], "out": []},
    "si.media.video.trim": {"in": ["video"], "out": ["video"]},
    "si.media.video.transcode": {"in": ["video"], "out": ["video"]},
    "si.media.video.thumbnail": {"in": ["video"], "out": ["image"]},
    "si.document.read": {"in": [], "out": ["text"]},
    "si.document.write": {"in": [], "out": ["document"]},
    "si.image.crop": {"in": ["image"], "out": ["image"]},
    "si.image.resize": {"in": ["image"], "out": ["image"]},
    "si.image.export": {"in": ["image"], "out": []},
    "si.image.mask": {"in": ["image"], "out": ["image"]},
    "si.image.composite": {"in": [], "out": ["image"]},
    "si.image.adjust": {"in": ["image"], "out": ["image"]},
    "si.media.audio.concat": {"in": [], "out": ["audio"]},
    "si.media.video.concat": {"in": [], "out": ["video"]},
    "si.media.video.extract_audio": {"in": ["video"], "out": ["audio"]},
    "si.media.video.mux_audio": {"in": ["video"], "out": ["video"]},
    "si.3d.box": {"in": [], "out": ["geometry"]},
    "si.3d.import": {"in": [], "out": ["geometry"]},
    "si.3d.image": {"in": [], "out": ["geometry"]},
    "si.3d.transform": {"in": ["geometry"], "out": ["geometry"]},
    "si.3d.export": {"in": ["geometry"], "out": []},
    "si.midi.device.input": {"in": [], "out": ["midi"]},
    "si.midi.device.output": {"in": ["midi"], "out": []},
    "si.audio.device.input": {"in": [], "out": ["audio"]},
    "si.audio.device.output": {"in": ["audio"], "out": []},
    "si.music.project": {"in": [], "out": ["score"]},
    "si.music.score": {"in": [], "out": ["score"]},
    "si.music.synth": {"in": ["score"], "out": ["audio"]},
    "si.music.render": {"in": ["score"], "out": ["audio"]},
    "si.music.instrument": {"in": ["midi"], "out": ["audio"]},
    "si.music.midi.import": {"in": [], "out": ["score"]},
    "si.music.midi.export": {"in": ["score"], "out": ["midi"]},
}


def _port_types(ntype: str, direction: str) -> list[str] | None:
    spec = PORT_TYPES.get(ntype)
    if not spec:
        return None
    return spec.get(direction)


def _resolve_slot(ports: list[str] | None, value, direction: str) -> str:
    if not ports:
        return str(value or ("out" if direction == "out" else "in"))
    raw = str(value or "").strip()
    defaults = ("out", "in", "")
    if raw in defaults:
        return ports[0]
    if raw not in ports:
        raise ValueError("unknown " + direction + " slot: " + raw)
    return raw


def _slot_type(ports: list[str] | None, slot: str) -> str:
    if not ports:
        return ""
    return slot if slot in ports else ""


def validate_graph(owner_sases_id: str, graph: dict) -> dict:
    if not isinstance(graph, dict):
        raise ValueError("graph must be an object")
    nodes = graph.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("graph.nodes required")
    if len(nodes) > 100:
        raise ValueError("too many nodes")
    seen = set()
    out_nodes = []
    for n in nodes:
        if not isinstance(n, dict):
            raise ValueError("invalid node")
        nid = str(n.get("id") or "").strip()
        ntype = str(n.get("node_type") or "").strip()
        if not nid or nid in seen:
            raise ValueError("duplicate or empty node id")
        seen.add(nid)
        cat = node_catalog_service.get_node(ntype)
        if not cat:
            raise ValueError("unknown node_type: " + ntype)
        if cat.get("scope") != "official" and cat.get("owner_sases_id") != owner_sases_id:
            raise ValueError("node not owned: " + ntype)
        x = float(n.get("x", 0) or 0)
        y = float(n.get("y", 0) or 0)
        z = float(n.get("z", 0) or 0)
        out_nodes.append({"id": nid, "node_type": ntype, "x": x, "y": y, "z": z, "config": n.get("config") or {}})
    type_by_id = {str(n["id"]): str(n["node_type"]) for n in out_nodes}
    edges = graph.get("edges") or []
    if not isinstance(edges, list) or len(edges) > 200:
        raise ValueError("invalid edges")
    out_edges = []
    used_inputs = set()
    for e in edges:
        if not isinstance(e, dict):
            raise ValueError("invalid edge")
        a = str(e.get("from") or "").strip()
        b = str(e.get("to") or "").strip()
        if a not in seen or b not in seen or a == b:
            raise ValueError("invalid edge endpoint")
        out_ports = _port_types(type_by_id[a], "out")
        in_ports = _port_types(type_by_id[b], "in")
        from_slot = _resolve_slot(out_ports, e.get("from_port"), "out")
        to_slot = _resolve_slot(in_ports, e.get("to_port"), "in")
        if (b, to_slot) in used_inputs:
            raise ValueError("input slot already connected: " + b + "." + to_slot)
        used_inputs.add((b, to_slot))
        out_type = _slot_type(out_ports, from_slot)
        in_type = _slot_type(in_ports, to_slot)
        _compat = out_type == in_type or out_type == "any" or in_type == "any" or {out_type, in_type} <= {"score", "midi", "project"}
        if out_type and in_type and not _compat:
            raise ValueError("port type mismatch: " + out_type + " -> " + in_type)
        out_edges.append({"from": a, "to": b, "from_slot": from_slot, "to_slot": to_slot,
                          "from_port": from_slot, "to_port": to_slot})
    return {"schema_version": 2, "nodes": out_nodes, "edges": out_edges}


def create_graph(owner_sases_id: str, name: str, description: str = "", graph: dict | None = None) -> dict:
    ensure_schema()
    graph = graph or {}
    if not graph.get("nodes"):
        clean = {"schema_version": 2, "nodes": [], "edges": []}
    else:
        clean = validate_graph(owner_sases_id, graph) if graph.get("nodes") else {"schema_version": 2, "nodes": [], "edges": []}
    uid = "g_" + secrets.token_hex(8)
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO node_graphs(graph_uid,owner_sases_id,name,description,status,graph_json,version,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                    (uid, owner_sases_id, name or "未命名图", description or "", "draft", json.dumps(clean, ensure_ascii=False), 1, _now(), _now()))
    try:
        from core.services import scene_object_service
        scene_object_service.sync_graph(owner_sases_id, uid, clean)
    except Exception:
        pass
    _snapshot_current(owner_sases_id, uid, "create", "initial")
    return get_graph(owner_sases_id, uid) or {}


def list_graphs(owner_sases_id: str) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_graphs WHERE owner_sases_id=? ORDER BY updated_at DESC", (owner_sases_id,))
        return [_row(r) for r in cur.fetchall()]


def get_graph(owner_sases_id: str, graph_uid: str) -> dict | None:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_graphs WHERE graph_uid=? AND owner_sases_id=?", (graph_uid, owner_sases_id))
        r = cur.fetchone()
        if not r:
            return None
        g = _row(r)
        graph = g.get("graph") or {}
        if graph.get("nodes"):
            try:
                g["graph"] = validate_graph(owner_sases_id, graph)
            except Exception:
                pass
        elif not graph.get("schema_version"):
            g["graph"] = {"schema_version": 2, "nodes": [], "edges": []}
        return g


def update_graph(owner_sases_id: str, graph_uid: str, fields: dict) -> dict:
    g = get_graph(owner_sases_id, graph_uid)
    if not g:
        raise KeyError("not found")
    graph = fields.get("graph", g.get("graph") or {})
    clean = validate_graph(owner_sases_id, graph) if graph.get("nodes") else {"schema_version": 2, "nodes": [], "edges": []}
    name = str(fields.get("name", g.get("name") or ""))
    description = str(fields.get("description", g.get("description") or ""))
    status = str(fields.get("status", g.get("status") or "draft"))
    if status not in ("draft", "published"):
        raise ValueError("invalid status")
    _source = str(fields.get("_source") or "update")
    _label = str(fields.get("_label") or "")
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE node_graphs SET name=?,description=?,status=?,graph_json=?,version=version+1,updated_at=? WHERE graph_uid=? AND owner_sases_id=?",
                    (name, description, status, json.dumps(clean, ensure_ascii=False), _now(), graph_uid, owner_sases_id))
    try:
        from core.services import scene_object_service
        scene_object_service.sync_graph(owner_sases_id, graph_uid, clean)
    except Exception:
        pass
    _snapshot_current(owner_sases_id, graph_uid, _source, _label)
    return get_graph(owner_sases_id, graph_uid) or {}


def delete_graph(owner_sases_id: str, graph_uid: str) -> None:
    if not get_graph(owner_sases_id, graph_uid):
        raise KeyError("not found")
    with db_cursor(commit=True) as cur:
        cur.execute("DELETE FROM node_graphs WHERE graph_uid=? AND owner_sases_id=?", (graph_uid, owner_sases_id))
        cur.execute("DELETE FROM node_graph_versions WHERE graph_uid=? AND owner_sases_id=?", (graph_uid, owner_sases_id))
    try:
        from core.services import scene_object_service
        scene_object_service.delete_for_graph(owner_sases_id, graph_uid)
    except Exception:
        pass


class VersionConflict(Exception):
    pass


def apply_patch(owner_sases_id: str, graph_uid: str, base_version: int, ops: list) -> dict:
    g = get_graph(owner_sases_id, graph_uid)
    if not g:
        raise KeyError("not found")
    if int(base_version) != int(g.get("version") or 0):
        raise VersionConflict("graph version conflict")
    graph = g.get("graph") or {}
    nodes = [dict(n) for n in (graph.get("nodes") or [])]
    edges = [dict(e) for e in (graph.get("edges") or [])]
    by_id = {str(n["id"]): n for n in nodes}
    for op in ops or []:
        if not isinstance(op, dict):
            raise ValueError("invalid op")
        kind = str(op.get("op") or "")
        if kind == "add_node":
            nid = str(op.get("id") or "").strip()
            if not nid or nid in by_id:
                raise ValueError("duplicate or empty node id")
            ntype = str(op.get("node_type") or "").strip()
            cat = node_catalog_service.get_node(ntype)
            if not cat:
                raise ValueError("unknown node_type: " + ntype)
            if cat.get("scope") != "official" and cat.get("owner_sases_id") != owner_sases_id:
                raise ValueError("node not owned: " + ntype)
            n = {"id": nid, "node_type": ntype, "x": float(op.get("x", 0) or 0),
                 "y": float(op.get("y", 0) or 0), "z": float(op.get("z", 0) or 0),
                 "config": op.get("config") or {}}
            nodes.append(n); by_id[nid] = n
        elif kind in ("move", "update_node"):
            nid = str(op.get("id") or "")
            if nid not in by_id:
                raise ValueError("node not found: " + nid)
            for key in ("x", "y", "z"):
                if key in op:
                    by_id[nid][key] = float(op[key] or 0)
            if kind == "update_node" and "config" in op:
                by_id[nid]["config"] = op.get("config") or {}
        elif kind == "remove":
            nid = str(op.get("id") or "")
            if nid not in by_id:
                raise ValueError("node not found: " + nid)
            nodes = [n for n in nodes if str(n["id"]) != nid]
            by_id.pop(nid, None)
            edges = [e for e in edges if str(e.get("from")) != nid and str(e.get("to")) != nid]
        elif kind == "connect":
            a, b = str(op.get("from") or ""), str(op.get("to") or "")
            if a not in by_id or b not in by_id or a == b:
                raise ValueError("invalid edge endpoint")
            if any(str(e.get("from")) == a and str(e.get("to")) == b for e in edges):
                raise ValueError("edge already exists")
            edges.append({"from": a, "to": b, "from_port": str(op.get("from_port") or "out"), "to_port": str(op.get("to_port") or "in")})
        elif kind == "disconnect":
            a, b = str(op.get("from") or ""), str(op.get("to") or "")
            edges = [e for e in edges if not (str(e.get("from")) == a and str(e.get("to")) == b)]
        else:
            raise ValueError("unknown op: " + kind)
    clean = validate_graph(owner_sases_id, {"nodes": nodes, "edges": edges}) if nodes else {"schema_version": 2, "nodes": [], "edges": []}
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE node_graphs SET graph_json=?,version=version+1,updated_at=? WHERE graph_uid=? AND owner_sases_id=?",
                    (json.dumps(clean, ensure_ascii=False), _now(), graph_uid, owner_sases_id))
    try:
        from core.services import scene_object_service
        scene_object_service.sync_graph(owner_sases_id, graph_uid, clean)
    except Exception:
        pass
    _snapshot_current(owner_sases_id, graph_uid, "patch", "")
    return get_graph(owner_sases_id, graph_uid) or {}

def list_versions(owner_sases_id: str, graph_uid: str) -> list[dict]:
    ensure_schema()
    if not get_graph(owner_sases_id, graph_uid):
        raise KeyError("not found")
    with db_cursor() as cur:
        rows = cur.execute(
            "SELECT version,name,description,status,source,label,created_at,graph_json FROM node_graph_versions "
            "WHERE graph_uid=? AND owner_sases_id=? ORDER BY version DESC", (graph_uid, owner_sases_id),
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        try:
            g = json.loads(d.pop("graph_json", "{}") or "{}")
            d["node_count"] = len(g.get("nodes") or [])
            d["edge_count"] = len(g.get("edges") or [])
        except Exception:
            d["node_count"] = 0; d["edge_count"] = 0
        out.append(d)
    return out


def get_version(owner_sases_id: str, graph_uid: str, version: int) -> dict | None:
    ensure_schema()
    if not get_graph(owner_sases_id, graph_uid):
        raise KeyError("not found")
    with db_cursor() as cur:
        row = cur.execute(
            "SELECT * FROM node_graph_versions WHERE graph_uid=? AND owner_sases_id=? AND version=?",
            (graph_uid, owner_sases_id, int(version)),
        ).fetchone()
    if not row:
        return None
    d = dict(row)
    try:
        d["graph"] = json.loads(d.pop("graph_json", "{}") or "{}")
    except Exception:
        d["graph"] = {}
    return d


def restore_version(owner_sases_id: str, graph_uid: str, version: int) -> dict:
    snap = get_version(owner_sases_id, graph_uid, version)
    if not snap:
        raise KeyError("version not found")
    return update_graph(owner_sases_id, graph_uid, {
        "name": snap.get("name") or "",
        "description": snap.get("description") or "",
        "status": snap.get("status") or "draft",
        "graph": snap.get("graph") or {},
        "_source": "restore",
        "_label": "restore v" + str(version),
    })

