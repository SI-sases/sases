"""Turn a natural-language edit request into a graph patch proposal."""
from __future__ import annotations

import asyncio
import json
import re

from core.services import chat_service, node_catalog_service, node_graph_service, image_ocr_service

PROMPT = """你是 SASES 节点编辑器的图编辑助手。
只输出 JSON，不要解释。
格式：{"ops":[ ... ]}
只允许这些 op：add_node, move, update_node, remove, connect, disconnect。
add_node 必须有 id, node_type, x, y, z。
connect 必须有 from, to。
只能使用给出的 node_type，不能编造。
用户需求：{request}
当前图：{graph}
可用节点：{catalog}

3D/STL/logo 3D 规则：
- 只用 si.3d.box / si.3d.import / si.3d.transform / si.3d.export。
- 不要用 si.user / si.agent / si.task 冒充 3D 流程。
- 如果输入是图片/logo，使用 si.3d.image，config.path 填附件的 url 或 file_id。
- 如果没有附件路径，不要生成空壳图，返回 {"ops":[]}。
"""


def _extract_json(text: str) -> dict:
    text = (text or "").strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("model did not return JSON")
    return json.loads(m.group(0))


async def propose(user_id: int, owner_sases_id: str, graph_uid: str, request: str, attachments: list | None = None, references: list | None = None, agent_id: str = "") -> dict:
    g = node_graph_service.get_graph(owner_sases_id, graph_uid)
    if not g:
        raise KeyError("graph not found")
    catalog = node_catalog_service.list_nodes(owner_sases_id)
    allowed = [{"node_type": n["node_uid"], "title": n.get("title", ""), "scope": n.get("scope", "")} for n in catalog]
    extra = ""
    if attachments:
        details = []
        for a in attachments[:3]:
            if not isinstance(a, dict):
                continue
            details.append("附件：" + str(a.get("name") or "") + " url=" + str(a.get("url") or "") + " file_id=" + str(a.get("file_id") or ""))
            desc = await asyncio.to_thread(image_ocr_service.describe_attachment, user_id, a)
            name = desc.get("name") or a.get("name") or ""
            text = (desc.get("text") or "").strip()
            if text.startswith("[OCR unavailable"):
                text = ""
            if text:
                details.append(f"图片 {name} 的文字：\n{text}")
            else:
                details.append(f"图片 {name}（{desc.get('width',0)}x{desc.get('height',0)}，未识别到文字）")
        if details:
            extra = "\n用户附带图片，已做本地 OCR：\n" + "\n".join(details)
    if references:
        try:
            extra += "\n用户引用节点：\n" + json.dumps(references[:6], ensure_ascii=False)[:6000]
        except Exception:
            pass
    prompt = (PROMPT.replace("{request}", (request + extra)[:12000])
              .replace("{graph}", json.dumps(g.get("graph") or {}, ensure_ascii=False)[:12000])
              .replace("{catalog}", json.dumps(allowed, ensure_ascii=False)[:8000]))
    last_exc = None
    data = None
    usage = {}
    text = ""
    for _attempt in range(2):
        try:
            if agent_id:
                text = await chat_service.call_agent_chat(user_id, str(agent_id), prompt)
                usage = {}
            else:
                result = await chat_service.call_default_agent_chat(user_id, prompt, return_usage=True)
                if isinstance(result, tuple):
                    text, usage = result
                else:
                    text, usage = result, {}
            data = _extract_json(text)
            if isinstance(data.get("ops"), list):
                break
            raise ValueError("missing ops")
        except Exception as exc:
            last_exc = exc
            if _attempt == 0:
                await asyncio.sleep(0.6)
    if data is None or not isinstance(data.get("ops"), list):
        raise last_exc or ValueError("model did not return ops")
    ops = data.get("ops")
    if not isinstance(ops, list):
        raise ValueError("missing ops")
    existing = {str(n.get("id")) for n in (g.get("graph") or {}).get("nodes") or []}
    used = set(existing)
    mapping = {}
    import secrets
    for op in ops:
        if not isinstance(op, dict):
            continue
        if str(op.get("op")) == "add_node":
            oid = str(op.get("id") or "")
            if not oid or oid in used:
                new_id = (oid or "node") + "_" + secrets.token_hex(2)
                while new_id in used:
                    new_id = (oid or "node") + "_" + secrets.token_hex(2)
                mapping[oid] = new_id
                op["id"] = new_id
                used.add(new_id)
    for op in ops:
        for key in ("id", "from", "to"):
            if isinstance(op, dict) and str(op.get(key) or "") in mapping:
                op[key] = mapping[str(op[key])]
    # A connect to an occupied input replaces the old edge instead of failing 400.
    edges = (g.get("graph") or {}).get("edges") or []
    extra = []
    seen = set()
    for op in ops:
        if not isinstance(op, dict) or str(op.get("op")) != "connect":
            continue
        to_id = str(op.get("to") or "")
        from_id = str(op.get("from") or "")
        for e in edges:
            if str(e.get("to") or "") != to_id:
                continue
            if str(e.get("from") or "") == from_id:
                continue
            key = (str(e.get("from") or ""), to_id)
            if key in seen:
                continue
            seen.add(key)
            extra.append({"op": "disconnect", "from": e.get("from"), "to": e.get("to"),
                          "from_port": e.get("from_slot") or e.get("from_port"),
                          "to_port": e.get("to_slot") or e.get("to_port")})
    if extra:
        ops = extra + ops
    return {"graph_uid": graph_uid, "base_version": g.get("version"), "ops": ops, "reply": text[:1000], "usage": usage}
