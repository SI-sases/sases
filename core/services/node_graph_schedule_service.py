"""Dependency layers for node graph execution."""
from __future__ import annotations


def layers(graph: dict) -> list[dict]:
    nodes = {str(n.get("id")): n for n in (graph.get("nodes") or [])}
    indeg = {k: 0 for k in nodes}
    adj = {k: [] for k in nodes}
    for e in graph.get("edges") or []:
        a, b = str(e.get("from")), str(e.get("to"))
        if a in nodes and b in nodes:
            adj[a].append(b); indeg[b] += 1
    out = []
    level = 0
    ready = [k for k, v in indeg.items() if v == 0]
    while ready:
        out.append({"level": level, "nodes": [{"id": n, "node_type": str(nodes[n].get("node_type") or "")} for n in ready]})
        nxt = []
        for k in ready:
            for m in adj[k]:
                indeg[m] -= 1
                if indeg[m] == 0:
                    nxt.append(m)
        ready = nxt; level += 1
    if sum(len(x["nodes"]) for x in out) != len(nodes):
        raise ValueError("graph has a cycle")
    return out
