"""Minimal graph runner: plan, tool nodes, agent nodes."""
from __future__ import annotations

import asyncio
import json
import secrets
import time

from core.db import db_cursor, _ensure_column
from core.services import chat_service, node_graph_service, tool_policy


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS node_graph_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                graph_uid TEXT NOT NULL,
                node_id TEXT NOT NULL,
                run_id TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT '',
                result_json TEXT NOT NULL DEFAULT '{}',
                updated_at TEXT NOT NULL,
                UNIQUE(graph_uid,node_id)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS node_graph_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT UNIQUE NOT NULL,
                graph_uid TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                result_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                finished_at TEXT NOT NULL DEFAULT ''
            )
        """)
        _ensure_column(cur, "node_graph_runs", "parent_run_id", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(cur, "node_graph_runs", "conversation_id", "INTEGER")


def _order(graph: dict) -> list[str]:
    nodes = {str(n["id"]): n for n in (graph.get("nodes") or [])}
    indeg = {k: 0 for k in nodes}
    adj = {k: [] for k in nodes}
    for e in graph.get("edges") or []:
        a, b = str(e.get("from")), str(e.get("to"))
        if a in nodes and b in nodes:
            adj[a].append(b); indeg[b] += 1
    q = [k for k, v in indeg.items() if v == 0]
    out = []
    while q:
        k = q.pop(0); out.append(k)
        for nxt in adj[k]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0: q.append(nxt)
    if len(out) != len(nodes):
        raise ValueError("graph has a cycle")
    return out


NODE_PRICES = {"si.agent": 2.0, "si.subagent": 2.0}


def quote_graph(graph: dict) -> dict:
    items = []
    total = 0.0
    for n in graph.get("nodes") or []:
        ntype = str(n.get("node_type") or "")
        cost = float(NODE_PRICES.get(ntype, 0.0))
        items.append({"id": n.get("id"), "node_type": ntype, "cost": cost})
        total += cost
    return {"estimated_cost": round(total, 6), "items": items}


def _run_3d_job(graph_uid: str, nid: str, ntype: str, cfg: dict, upstream: list, user_id: int) -> dict:
    from core.services import geometry_service, node_job_service
    job = node_job_service.create_job(graph_uid, nid, ntype, user_id)
    node_job_service.update_job(job["job_id"], status="running", progress=5)
    last_exc = None
    out = None
    for attempt in range(1, 4):
        try:
            out = geometry_service.run_node(ntype, cfg, upstream)
            try:
                artifact = node_job_service.register_file(out.get("output") or "", graph_uid, nid, user_id, "geometry", out.get("format") or "")
                out["artifact_id"] = artifact["artifact_id"]
            except Exception:
                pass
            out["job_id"] = job["job_id"]
            node_job_service.update_job(job["job_id"], status="succeeded", progress=100)
            last_exc = None
            break
        except Exception as exc:
            last_exc = exc
            node_job_service.update_job(job["job_id"], status="running", progress=min(90, 5 + attempt * 25), error=str(exc))
    if last_exc is not None:
        node_job_service.update_job(job["job_id"], status="failed", error=str(last_exc))
        return {"id": nid, "type": ntype, "ok": False, "error": str(last_exc)[:300], "job_id": job["job_id"], "child_run_id": job["job_id"]}
    return {"id": nid, "type": ntype, "ok": True, "result": out, "job_id": job["job_id"], "child_run_id": job["job_id"]}


def _report_node_failure(graph_uid: str, node_id: str, node_type: str, error: str, attempts: int, user_id: int, job_id: str = "", parent_run_id: str = "", child_run_id: str = "") -> None:
    try:
        import json as _json
        from core.services import feedback_inbox_service
        body = {"graph_uid": graph_uid, "node_id": node_id, "node_type": node_type,
                "attempts": attempts, "error": str(error)[:2000], "user_id": int(user_id), "parent_run_id": parent_run_id}
        feedback_inbox_service.add(source="node_graph", severity="P1",
                                   title="节点执行失败：" + node_type,
                                   body=_json.dumps(body, ensure_ascii=False),
                                   dedupe_key="node_graph:" + graph_uid + ":" + node_id + ":" + node_type)
    except Exception:
        pass
    try:
        import json as _json
        from core.services import incident_service, agent_feedback_service
        incident_service.record(parent_run_id=(parent_run_id or graph_uid), child_run_id=(child_run_id or job_id), agent_id=node_type,
                                status="failed", error_code=agent_feedback_service.classify(error),
                                retryable=True, attempts=int(attempts),
                                evidence=_json.dumps({"node_id": node_id, "error": str(error)[:1500]}, ensure_ascii=False),
                                suggested_action="主 AGI 检查节点配置或替换节点后重试")
    except Exception:
        pass


async def run(user_id: int, owner_sases_id: str, graph_uid: str, dry_run: bool = True, approve: bool = False, max_cost: float | None = None, parent_run_id: str = "", conversation_id: int | None = None, run_id: str = "") -> dict:
    g = node_graph_service.get_graph(owner_sases_id, graph_uid)
    if not g:
        raise KeyError("graph not found")
    order = _order(g.get("graph") or {})
    nodes = {str(n["id"]): n for n in (g.get("graph") or {}).get("nodes", [])}
    plan = [{"id": nid, "node_type": nodes[nid].get("node_type")} for nid in order]
    price = quote_graph(g.get("graph") or {})
    if max_cost is not None and price["estimated_cost"] > float(max_cost) + 1e-9:
        raise ValueError("estimated cost exceeds max_cost")
    if dry_run:
        return {"graph_uid": graph_uid, "dry_run": True, "plan": plan, "quote": price}
    ensure_schema()
    run_id = str(run_id or ("gr_" + secrets.token_hex(8)))
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT OR IGNORE INTO node_graph_runs(run_id,graph_uid,user_id,status,created_at,parent_run_id,conversation_id) VALUES(?,?,?,?,?,?,?)", (run_id, graph_uid, user_id, "running", _now(), str(parent_run_id or ""), conversation_id))
        cur.execute("UPDATE node_graph_runs SET status='running' WHERE run_id=?", (run_id,))
    cost = float(price["estimated_cost"])
    charged = False
    if cost > 0:
        from core.services import credit_ledger_service as _ledger
        with db_cursor(commit=True) as cur:
            _ledger.ensure_user_account_cur(cur, user_id)
            _ledger.hold_cur(cur, "user:" + str(int(user_id)), "graph_run:" + run_id, cost, "graph_run", run_id, "graph_run:" + run_id)
            _ledger.sync_user_projection_cur(cur, int(user_id))
        charged = True
    results = []
    by_id_results = {}
    edges = (g.get("graph") or {}).get("edges") or []
    status = "completed"
    parallel_done = set()
    # Independent agent/subagent roots can run as parallel child AGIs.
    agent_roots = [nid for nid in order
                   if nid not in parallel_done and str(nodes[nid].get("node_type") or "") in ("si.agent", "si.subagent")
                   and not any(str(e.get("to")) == str(nid) for e in edges)]
    if len(agent_roots) > 1:
        async def _run_agent_root(nid):
            n = nodes[nid]; ntype = str(n.get("node_type") or "")
            cfg = n.get("config") or {}
            prompt = str(cfg.get("prompt") or "").strip()
            if not prompt:
                return {"id": nid, "type": ntype, "ok": False, "error": ntype + " requires config.prompt"}
            child_run_id = "child_" + secrets.token_hex(6)
            try:
                text = await chat_service.call_default_agent_chat(user_id, prompt)
                return {"id": nid, "type": ntype, "ok": True, "result": str(text)[:1000], "child_run_id": child_run_id}
            except Exception as exc:
                return {"id": nid, "type": ntype, "ok": False, "error": str(exc)[:300], "child_run_id": child_run_id}
        _outs = await asyncio.gather(*[_run_agent_root(nid) for nid in agent_roots], return_exceptions=True)
        for nid, out in zip(agent_roots, _outs):
            if isinstance(out, Exception):
                out = {"id": nid, "type": str(nodes[nid].get("node_type") or ""), "ok": False, "error": str(out)[:300]}
            results.append(out); parallel_done.add(nid)
            if out.get("ok"):
                by_id_results[nid] = out
            else:
                status = "partial"
                _report_node_failure(graph_uid, nid, str(nodes[nid].get("node_type") or ""), str(out.get("error") or ""), 1, user_id, "", parent_run_id, str(out.get("child_run_id") or ""))
    # Independent 3D roots can also run as parallel branches.
    geom_roots = [nid for nid in order
                  if nid not in parallel_done and str(nodes[nid].get("node_type") or "").startswith("si.3d.")
                  and not any(str(e.get("to")) == str(nid) for e in edges)]
    if len(geom_roots) > 1:
        from core.services import geometry_service as _geom, node_job_service as _jobs
        async def _run_geom_root(nid):
            n = nodes[nid]; ntype = str(n.get("node_type") or ""); cfg = n.get("config") or {}
            job = _jobs.create_job(graph_uid, nid, ntype, user_id)
            _jobs.update_job(job["job_id"], status="running", progress=5)
            last = None
            for attempt in range(1, 4):
                try:
                    out = await asyncio.to_thread(_geom.run_node, ntype, cfg, [])
                    try:
                        art = _jobs.register_file(out.get("output") or "", graph_uid, nid, user_id, "geometry", out.get("format") or "")
                        out["artifact_id"] = art["artifact_id"]
                    except Exception:
                        pass
                    out["job_id"] = job["job_id"]
                    _jobs.update_job(job["job_id"], status="succeeded", progress=100)
                    return {"id": nid, "type": ntype, "ok": True, "result": out, "child_run_id": job["job_id"]}
                except Exception as exc:
                    last = exc
                    _jobs.update_job(job["job_id"], status="running", progress=min(90, 5 + attempt * 25), error=str(exc))
            _jobs.update_job(job["job_id"], status="failed", error=str(last))
            return {"id": nid, "type": ntype, "ok": False, "error": str(last)[:300], "job_id": job["job_id"], "child_run_id": job["job_id"]}
        _gouts = await asyncio.gather(*[_run_geom_root(nid) for nid in geom_roots], return_exceptions=True)
        for nid, out in zip(geom_roots, _gouts):
            if isinstance(out, Exception):
                out = {"id": nid, "type": str(nodes[nid].get("node_type") or ""), "ok": False, "error": str(out)[:300]}
            results.append(out); parallel_done.add(nid)
            if out.get("ok"):
                by_id_results[nid] = out
            else:
                status = "partial"
                _report_node_failure(graph_uid, nid, str(nodes[nid].get("node_type") or ""), str(out.get("error") or ""), 3, user_id, str(out.get("job_id") or ""), parent_run_id, str(out.get("child_run_id") or ""))
    # 3D dependency layers: each layer runs in parallel when all nodes are 3D.
    try:
        from core.services import node_graph_schedule_service as _sched
        _layers = _sched.layers(g.get("graph") or {})
        for _layer in _layers:
            _ids = [x["id"] for x in _layer.get("nodes") or []]
            _ids = [x for x in _ids if x not in parallel_done]
            if len(_ids) < 2:
                continue
            if not all(str(nodes[x].get("node_type") or "").startswith("si.3d.") for x in _ids):
                continue
            _deps_ok = all(any(str(e.get("to")) == str(x) for e in edges) is False or
                           all(str(e.get("from")) in by_id_results for e in edges if str(e.get("to")) == str(x))
                           for x in _ids)
            if not _deps_ok:
                continue
            async def _run_layer_3d(x):
                ntype = str(nodes[x].get("node_type") or "")
                upstream = [by_id_results[e.get("from")] for e in edges if str(e.get("to")) == str(x) and e.get("from") in by_id_results]
                return await asyncio.to_thread(_run_3d_job, graph_uid, x, ntype, nodes[x].get("config") or {}, upstream, user_id)
            _louts = await asyncio.gather(*[_run_layer_3d(x) for x in _ids], return_exceptions=True)
            for x, out in zip(_ids, _louts):
                if isinstance(out, Exception):
                    out = {"id": x, "type": str(nodes[x].get("node_type") or ""), "ok": False, "error": str(out)[:300]}
                results.append(out); parallel_done.add(x)
                if out.get("ok"):
                    by_id_results[x] = out
                else:
                    status = "partial"
                    _report_node_failure(graph_uid, x, str(nodes[x].get("node_type") or ""), str(out.get("error") or ""), 3, user_id, str(out.get("job_id") or ""), parent_run_id, str(out.get("child_run_id") or ""))
    except ValueError:
        pass
    # Homogeneous agent/media/tool dependency layers also run in parallel.
    try:
        from core.services import node_graph_schedule_service as _sched2
        _layers2 = _sched2.layers(g.get("graph") or {})
        for _layer in _layers2:
            _ids = [x["id"] for x in _layer.get("nodes") or [] if x["id"] not in parallel_done]
            if len(_ids) < 2:
                continue
            if not all(str(nodes[x].get("node_type") or "") in ("si.agent", "si.subagent") for x in _ids) and not all(str(nodes[x].get("node_type") or "").startswith("si.media.") for x in _ids) and not all(str(nodes[x].get("node_type") or "") == "si.tool" for x in _ids):
                continue
            _deps_ok = all(all(str(e.get("from")) in by_id_results for e in edges if str(e.get("to")) == str(x)) for x in _ids)
            if not _deps_ok:
                continue
            async def _run_generic(x):
                ntype = str(nodes[x].get("node_type") or ""); cfg = nodes[x].get("config") or {}
                if ntype in ("si.agent", "si.subagent"):
                    prompt = str(cfg.get("prompt") or "").strip()
                    if not prompt:
                        return {"id": x, "type": ntype, "ok": False, "error": ntype + " requires config.prompt"}
                    cid = "child_" + secrets.token_hex(6)
                    try:
                        text = await chat_service.call_default_agent_chat(user_id, prompt)
                        return {"id": x, "type": ntype, "ok": True, "result": str(text)[:1000], "child_run_id": cid}
                    except Exception as exc:
                        return {"id": x, "type": ntype, "ok": False, "error": str(exc)[:300], "child_run_id": cid}
                if ntype.startswith("si.media."):
                    from core.services import media_service as _media2
                    try:
                        return {"id": x, "type": ntype, "ok": True, "result": await asyncio.to_thread(_media2.run_node, ntype, cfg)}
                    except Exception as exc:
                        return {"id": x, "type": ntype, "ok": False, "error": str(exc)[:300]}
                from core.services import tool_executor as _tools2
                tool = str(cfg.get("tool") or "")
                if not tool:
                    return {"id": x, "type": "si.tool", "ok": False, "error": "si.tool requires config.tool"}
                try:
                    out = await _tools2.run(tool, cfg.get("params") or {}, cfg, approve, run_id + ":" + x)
                    return {"id": x, "type": "si.tool", "ok": out.get("ok"), "result": out.get("result"), "servers": out.get("servers"), "error": out.get("error")}
                except Exception as exc:
                    return {"id": x, "type": "si.tool", "ok": False, "error": str(exc)[:300]}
            _gouts = await asyncio.gather(*[_run_generic(x) for x in _ids], return_exceptions=True)
            for x, out in zip(_ids, _gouts):
                if isinstance(out, Exception):
                    out = {"id": x, "type": str(nodes[x].get("node_type") or ""), "ok": False, "error": str(out)[:300]}
                results.append(out); parallel_done.add(x)
                if out.get("ok"):
                    by_id_results[x] = out
                else:
                    status = "partial"
                    _report_node_failure(graph_uid, x, str(nodes[x].get("node_type") or ""), str(out.get("error") or ""), 1, user_id, "", parent_run_id, str(out.get("child_run_id") or ""))
    except ValueError:
        pass
    # Independent media/tool roots can run in parallel too.
    media_roots = [nid for nid in order
                   if nid not in parallel_done and str(nodes[nid].get("node_type") or "").startswith("si.media.")
                   and not any(str(e.get("to")) == str(nid) for e in edges)]
    if len(media_roots) > 1:
        from core.services import media_service as _media
        async def _run_media_root(nid):
            n = nodes[nid]; ntype = str(n.get("node_type") or ""); cfg = n.get("config") or {}
            try:
                out = await asyncio.to_thread(_media.run_node, ntype, cfg)
                return {"id": nid, "type": ntype, "ok": True, "result": out}
            except Exception as exc:
                return {"id": nid, "type": ntype, "ok": False, "error": str(exc)[:300]}
        _mouts = await asyncio.gather(*[_run_media_root(nid) for nid in media_roots], return_exceptions=True)
        for nid, out in zip(media_roots, _mouts):
            if isinstance(out, Exception):
                out = {"id": nid, "type": str(nodes[nid].get("node_type") or ""), "ok": False, "error": str(out)[:300]}
            results.append(out); parallel_done.add(nid)
            if out.get("ok"):
                by_id_results[nid] = out
            else:
                status = "partial"
                _report_node_failure(graph_uid, nid, str(nodes[nid].get("node_type") or ""), str(out.get("error") or ""), 1, user_id, "", parent_run_id)
    tool_roots = [nid for nid in order
                  if nid not in parallel_done and str(nodes[nid].get("node_type") or "") == "si.tool"
                  and not any(str(e.get("to")) == str(nid) for e in edges)]
    if len(tool_roots) > 1:
        from core.services import tool_executor as _tools
        async def _run_tool_root(nid):
            n = nodes[nid]; cfg = n.get("config") or {}; tool = str(cfg.get("tool") or "")
            if not tool:
                return {"id": nid, "type": "si.tool", "ok": False, "error": "si.tool requires config.tool"}
            out = await _tools.run(tool, cfg.get("params") or {}, cfg, approve, run_id + ":" + nid)
            return {"id": nid, "type": "si.tool", "ok": out.get("ok"), "result": out.get("result"), "servers": out.get("servers"), "error": out.get("error")}
        _touts = await asyncio.gather(*[_run_tool_root(nid) for nid in tool_roots], return_exceptions=True)
        for nid, out in zip(tool_roots, _touts):
            if isinstance(out, Exception):
                out = {"id": nid, "type": "si.tool", "ok": False, "error": str(out)[:300]}
            results.append(out); parallel_done.add(nid)
            if out.get("ok"):
                by_id_results[nid] = out
            else:
                status = "partial"
                _report_node_failure(graph_uid, nid, "si.tool", str(out.get("error") or ""), 1, user_id, "", parent_run_id)
    try:
        for nid in order:
            if nid in parallel_done:
                continue
            n = nodes[nid]
            ntype = str(n.get("node_type") or "")
            cfg = n.get("config") or {}
            if ntype == "si.task":
                results.append({"id": nid, "type": ntype, "ok": True})
                continue
            if ntype == "si.tool":
                tool = str(cfg.get("tool") or "")
                args = cfg.get("params") or {}
                if not tool:
                    raise ValueError("si.tool requires config.tool")
                from core.services import tool_executor
                out = await tool_executor.run(tool, args, cfg, approve, run_id + ":" + nid)
                results.append({"id": nid, "type": ntype, "ok": out.get("ok"), "result": out.get("result"), "servers": out.get("servers"), "error": out.get("error")})
                if not out.get("ok"):
                    status = "failed"; break
                continue
            if ntype in ("si.agent", "si.subagent"):
                prompt = str(cfg.get("prompt") or "").strip()
                if not prompt:
                    raise ValueError(ntype + " requires config.prompt")
                text = await chat_service.call_default_agent_chat(user_id, prompt)
                results.append({"id": nid, "type": ntype, "ok": True, "result": str(text)[:1000]})
                continue
            if ntype.startswith("si.document."):
                from core.services import document_service, node_job_service
                job = node_job_service.create_job(graph_uid, nid, ntype, user_id)
                node_job_service.update_job(job["job_id"], status="running", progress=5)
                local_cfg = dict(cfg)
                if not local_cfg.get("path"):
                    for e in edges:
                        if str(e.get("to")) == str(nid) and e.get("from") in by_id_results:
                            r = (by_id_results[e.get("from")] or {}).get("result") or {}
                            local_cfg["path"] = r.get("output") or r.get("path") or ""
                            break
                try:
                    out = await asyncio.to_thread(document_service.run_node, ntype, local_cfg)
                    if out.get("output"):
                        art = node_job_service.register_file(out.get("output") or "", graph_uid, nid, user_id, "document", out.get("format") or "")
                        out["artifact_id"] = art["artifact_id"]
                    out["job_id"] = job["job_id"]
                    node_job_service.update_job(job["job_id"], status="succeeded", progress=100)
                    by_id_results[nid] = {"id": nid, "type": ntype, "ok": True, "result": out, "job_id": job["job_id"]}
                    results.append(by_id_results[nid])
                except Exception as exc:
                    node_job_service.update_job(job["job_id"], status="failed", error=str(exc))
                    _report_node_failure(graph_uid, nid, ntype, str(exc), 1, user_id, job["job_id"], parent_run_id)
                    results.append({"id": nid, "type": ntype, "ok": False, "error": str(exc)[:300], "job_id": job["job_id"]})
                    status = "partial"
                continue
            if ntype.startswith("si.image."):
                from core.services import image_edit_service, node_job_service
                job = node_job_service.create_job(graph_uid, nid, ntype, user_id)
                node_job_service.update_job(job["job_id"], status="running", progress=5)
                local_cfg = dict(cfg)
                if not local_cfg.get("path"):
                    for e in edges:
                        if str(e.get("to")) == str(nid) and e.get("from") in by_id_results:
                            r = (by_id_results[e.get("from")] or {}).get("result") or {}
                            local_cfg["path"] = r.get("output") or r.get("path") or ""
                            break
                try:
                    out = await asyncio.to_thread(image_edit_service.run_node, ntype, local_cfg)
                    art = node_job_service.register_file(out.get("output") or "", graph_uid, nid, user_id, "image", out.get("format") or "png")
                    out["artifact_id"] = art["artifact_id"]; out["job_id"] = job["job_id"]
                    node_job_service.update_job(job["job_id"], status="succeeded", progress=100)
                    by_id_results[nid] = {"id": nid, "type": ntype, "ok": True, "result": out, "job_id": job["job_id"]}
                    results.append(by_id_results[nid])
                except Exception as exc:
                    node_job_service.update_job(job["job_id"], status="failed", error=str(exc))
                    _report_node_failure(graph_uid, nid, ntype, str(exc), 1, user_id, job["job_id"], parent_run_id)
                    results.append({"id": nid, "type": ntype, "ok": False, "error": str(exc)[:300], "job_id": job["job_id"]})
                    status = "partial"
                continue
            if ntype.startswith("si.media."):
                from core.services import media_service, node_job_service
                job = node_job_service.create_job(graph_uid, nid, ntype, user_id)
                node_job_service.update_job(job["job_id"], status="running", progress=5)
                last = None
                out = None
                for attempt in range(1, 4):
                    try:
                        out = await asyncio.to_thread(media_service.run_node, ntype, cfg)
                        if out.get("output"):
                            art = node_job_service.register_file(out.get("output") or "", graph_uid, nid, user_id, "video" if ntype.startswith("si.media.video.") else "audio", out.get("format") or "")
                            out["artifact_id"] = art["artifact_id"]
                        out["job_id"] = job["job_id"]
                        node_job_service.update_job(job["job_id"], status="succeeded", progress=100)
                        last = None
                        break
                    except Exception as exc:
                        last = exc
                        node_job_service.update_job(job["job_id"], status="running", progress=min(90, 5 + attempt * 25), error=str(exc))
                if last is not None:
                    node_job_service.update_job(job["job_id"], status="failed", error=str(last))
                    _report_node_failure(graph_uid, nid, ntype, str(last), 3, user_id, job["job_id"], parent_run_id)
                    results.append({"id": nid, "type": ntype, "ok": False, "error": str(last)[:300], "job_id": job["job_id"]})
                    status = "partial"
                else:
                    by_id_results[nid] = {"id": nid, "type": ntype, "ok": True, "result": out, "job_id": job["job_id"]}
                    results.append(by_id_results[nid])
                continue
            if ntype.startswith("si.midi.device."):
                from core.services import midi_device_service, node_job_service
                job = node_job_service.create_job(graph_uid, nid, ntype, user_id)
                info = midi_device_service.resolve(cfg)
                node_job_service.update_job(job["job_id"], status="failed", error=info.get("error") or "midi device unbound")
                _report_node_failure(graph_uid, nid, ntype, info.get("error") or "midi device unbound", 1, user_id, job["job_id"], parent_run_id)
                results.append({"id": nid, "type": ntype, "ok": False, "error": info.get("error") or "midi device unbound", "result": info, "job_id": job["job_id"]})
                status = "partial"
                continue
            if ntype.startswith("si.audio.device."):
                from core.services import audio_device_service, node_job_service
                job = node_job_service.create_job(graph_uid, nid, ntype, user_id)
                node_job_service.update_job(job["job_id"], status="running", progress=5)
                try:
                    if ntype == "si.audio.device.input":
                        import uuid
                        out_path = str(__import__("pathlib").Path("data/artifacts") / ("rec_" + uuid.uuid4().hex[:16] + ".wav"))
                        info = await asyncio.to_thread(audio_device_service.record, cfg, out_path, float(cfg.get("duration") or 2.0))
                        art = node_job_service.register_file(info["output"], graph_uid, nid, user_id, "audio", "wav")
                        info["artifact_id"] = art["artifact_id"]; info["url"] = "/artifacts/" + __import__("pathlib").Path(info["output"]).name
                    else:
                        info = await asyncio.to_thread(audio_device_service.play, cfg)
                    node_job_service.update_job(job["job_id"], status="succeeded", progress=100)
                    by_id_results[nid] = {"id": nid, "type": ntype, "ok": True, "result": info, "job_id": job["job_id"]}
                    results.append(by_id_results[nid])
                except Exception as exc:
                    node_job_service.update_job(job["job_id"], status="failed", error=str(exc))
                    _report_node_failure(graph_uid, nid, ntype, str(exc), 1, user_id, job["job_id"], parent_run_id)
                    results.append({"id": nid, "type": ntype, "ok": False, "error": str(exc)[:300], "job_id": job["job_id"]})
                    status = "partial"
                continue
            if ntype == "si.music.instrument":
                from core.services import music_instrument_service
                from core.services import node_job_service
                job = node_job_service.create_job(graph_uid, nid, ntype, user_id)
                info = music_instrument_service.resolve(cfg)
                if info.get("status") == "unbound":
                    node_job_service.update_job(job["job_id"], status="failed", error=info.get("error") or "instrument unbound")
                    _report_node_failure(graph_uid, nid, ntype, info.get("error") or "instrument unbound", 1, user_id, job["job_id"], parent_run_id)
                    results.append({"id": nid, "type": ntype, "ok": False, "error": info.get("error") or "instrument unbound", "result": info, "job_id": job["job_id"]})
                    status = "partial"
                else:
                    node_job_service.update_job(job["job_id"], status="succeeded", progress=100)
                    by_id_results[nid] = {"id": nid, "type": ntype, "ok": True, "result": info, "job_id": job["job_id"]}
                    results.append(by_id_results[nid])
                continue
            if ntype.startswith("si.music."):
                from core.services import music_service, node_job_service
                job = node_job_service.create_job(graph_uid, nid, ntype, user_id)
                node_job_service.update_job(job["job_id"], status="running", progress=5)
                try:
                    upstream = [by_id_results[e.get("from")] for e in edges if str(e.get("to")) == str(nid) and e.get("from") in by_id_results]
                    out = await asyncio.to_thread(music_service.run_node, ntype, cfg, upstream)
                    if out.get("output"):
                        art = node_job_service.register_file(out.get("output") or "", graph_uid, nid, user_id, "audio", out.get("format") or "wav")
                        out["artifact_id"] = art["artifact_id"]
                    out["job_id"] = job["job_id"]
                    node_job_service.update_job(job["job_id"], status="succeeded", progress=100)
                    by_id_results[nid] = {"id": nid, "type": ntype, "ok": True, "result": out, "job_id": job["job_id"]}
                    results.append(by_id_results[nid])
                except Exception as exc:
                    node_job_service.update_job(job["job_id"], status="failed", error=str(exc))
                    _report_node_failure(graph_uid, nid, ntype, str(exc), 1, user_id, job["job_id"], parent_run_id)
                    results.append({"id": nid, "type": ntype, "ok": False, "error": str(exc)[:300], "job_id": job["job_id"]})
                    status = "partial"
                continue
            if ntype in ("si.3d.box", "si.3d.import", "si.3d.image", "si.3d.transform", "si.3d.export"):
                upstream = [by_id_results[e.get("from")] for e in edges if str(e.get("to")) == str(nid) and e.get("from") in by_id_results]
                out = _run_3d_job(graph_uid, nid, ntype, cfg, upstream, user_id)
                results.append(out)
                if not out.get("ok"):
                    _report_node_failure(graph_uid, nid, ntype, str(out.get("error") or ""), 3, user_id, out.get("job_id") or "", parent_run_id, out.get("child_run_id") or "")
                    status = "partial"
                else:
                    by_id_results[nid] = out
                continue
            results.append({"id": nid, "type": ntype, "ok": True, "skipped": True})
    except Exception as exc:
        status = "failed"
        results.append({"ok": False, "error": str(exc)[:300]})
    with db_cursor(commit=True) as cur:
        for r in results:
            if r.get("id"):
                cur.execute("INSERT INTO node_graph_results(graph_uid,node_id,run_id,status,result_json,updated_at) VALUES(?,?,?,?,?,?) ON CONFLICT(graph_uid,node_id) DO UPDATE SET run_id=excluded.run_id,status=excluded.status,result_json=excluded.result_json,updated_at=excluded.updated_at",
                            (graph_uid, str(r.get("id")), run_id, "ok" if r.get("ok") else "failed", json.dumps(r, ensure_ascii=False), _now()))
    if charged:
        from core.services import credit_ledger_service as _ledger
        with db_cursor(commit=True) as cur:
            if status == "completed":
                _ledger.settle_cur(cur, "graph_run:" + run_id, "platform:pool", cost, "graph_run", run_id, "graph_run_settle:" + run_id)
            else:
                _ledger.refund_cur(cur, "graph_run:" + run_id, "user:" + str(int(user_id)), cost, "graph_run", run_id, "graph_run_refund:" + run_id)
            _ledger.sync_user_projection_cur(cur, int(user_id))
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE node_graph_runs SET status=?,result_json=?,finished_at=? WHERE run_id=?", (status, json.dumps(results, ensure_ascii=False), _now(), run_id))
    return {"graph_uid": graph_uid, "run_id": run_id, "status": status, "results": results, "charged": cost if charged else 0}


def list_runs(user_id: int, graph_uid: str, limit: int = 20) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_graph_runs WHERE user_id=? AND graph_uid=? ORDER BY id DESC LIMIT ?", (int(user_id), graph_uid, int(limit)))
        return [dict(r) for r in cur.fetchall()]


def get_run(user_id: int, run_id: str) -> dict | None:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_graph_runs WHERE user_id=? AND run_id=?", (int(user_id), run_id))
        r = cur.fetchone()
        return dict(r) if r else None


def get_results(graph_uid: str) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_graph_results WHERE graph_uid=? ORDER BY updated_at DESC", (graph_uid,))
        return [dict(r) for r in cur.fetchall()]
