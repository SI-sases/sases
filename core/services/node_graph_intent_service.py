"""Turn a natural-language edit request into a graph patch proposal."""
from __future__ import annotations

import json
import re

from core.services import chat_service, node_catalog_service, node_graph_service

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


async def propose(user_id: int, owner_sases_id: str, graph_uid: str, request: str, attachments: list | None = None) -> dict:
    g = node_graph_service.get_graph(owner_sases_id, graph_uid)
    if not g:
        raise KeyError("graph not found")
    catalog = node_catalog_service.list_nodes(owner_sases_id)
    allowed = [{"node_type": n["node_uid"], "title": n.get("title", ""), "scope": n.get("scope", "")} for n in catalog]
    extra = ""
    if attachments:
        names = []
        for a in attachments[:6]:
            if isinstance(a, dict):
                names.append(str(a.get("name") or a.get("file_id") or ""))
        if names:
            extra = "\n用户附带图片：" + "、".join(names)
    prompt = (PROMPT.replace("{request}", (request + extra)[:2000])
              .replace("{graph}", json.dumps(g.get("graph") or {}, ensure_ascii=False)[:12000])
              .replace("{catalog}", json.dumps(allowed, ensure_ascii=False)[:8000]))
    text = await chat_service.call_default_agent_chat(user_id, prompt)
    data = _extract_json(text)
    ops = data.get("ops")
    if not isinstance(ops, list):
        raise ValueError("missing ops")
    return {"graph_uid": graph_uid, "base_version": g.get("version"), "ops": ops, "reply": text[:1000]}
