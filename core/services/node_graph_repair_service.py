"""Ask the main AGI to propose a repair patch for a failed node."""
from __future__ import annotations

from core.services import node_graph_intent_service, node_graph_service


async def propose(user_id: int, owner_sases_id: str, graph_uid: str, node_id: str = "", error: str = "") -> dict:
    g = node_graph_service.get_graph(owner_sases_id, graph_uid)
    if not g:
        raise KeyError("graph not found")
    node = next((n for n in (g.get("graph") or {}).get("nodes", []) if str(n.get("id")) == str(node_id)), None)
    request = (
        "节点执行失败，请只修复失败节点或替换为可用节点，保留其他节点和连线。\n"
        "失败节点：" + (str(node_id) or "(未知)") + "\n"
        "节点类型：" + (str(node.get("node_type")) if node else "(未知)") + "\n"
        "错误：" + str(error or "(未提供)")[:1500] + "\n"
        "优先修配置；配置无法修时换节点；不要删除无关节点。"
    )
    result = await node_graph_intent_service.propose(user_id, owner_sases_id, graph_uid, request)
    return {"graph_uid": graph_uid, "node_id": node_id, "ops": result.get("ops") or [],
            "reply": result.get("reply") or "", "usage": result.get("usage") or {}}
