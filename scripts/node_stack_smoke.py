"""Read/write smoke test for the node stack. Cleans up its own graph/node."""
import json
import sys
import urllib.request
import urllib.error

from jose import jwt
from core.auth_service import SECRET_KEY

BASE = "http://127.0.0.1:8001"
TOKEN = jwt.encode({"sub": "7"}, SECRET_KEY, algorithm="HS256")
TOKEN1 = jwt.encode({"sub": "1"}, SECRET_KEY, algorithm="HS256")
HEADERS = {"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"}


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, headers=HEADERS, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def main():
    checks = []
    for path in ("/health", "/node-assets", "/features", "/node-kinds"):
        status, data = call("GET", path)
        checks.append((path, status))
    status, g = call("POST", "/node-graphs", {"name": "Smoke", "graph": {"nodes": [{"id": "a", "node_type": "si.task", "x": 0, "y": 0, "z": 0}], "edges": []}})
    uid = g.get("graph_uid") if isinstance(g, dict) else None
    checks.append(("/node-graphs POST", status))
    if uid:
        checks.append(("/node-graphs/run", call("POST", f"/node-graphs/{uid}/run", {"dry_run": False, "max_cost": 0})[0]))
        checks.append(("/node-graphs/results", call("GET", f"/node-graphs/{uid}/results")[0]))
        checks.append(("/node-graphs DELETE", call("DELETE", f"/node-graphs/{uid}")[0]))
    # market: free listing + buyer order + entitlement
    status, a = call("GET", "/node-assets")
    published = [x for x in (a.get("assets") or []) if x.get("published")] if isinstance(a, dict) else []
    if published:
        node_uid = published[0]["node_uid"]
        status, listing = call("POST", "/market/listings", {"node_uid": node_uid, "price": 0})
        checks.append(("/market/listings POST", status))
        if isinstance(listing, dict) and listing.get("listing_id"):
            data = json.dumps({"listing_id": listing["listing_id"]}).encode()
            req = urllib.request.Request(BASE + "/market/node-orders", data=data,
                                         headers={"Authorization": "Bearer " + TOKEN1, "Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=15) as r:
                order = json.loads(r.read().decode())
            checks.append(("/market/node-orders POST", 200))
            order_id = order.get("order_id")
            if order_id:
                req = urllib.request.Request(BASE + f"/market/node-orders/{order_id}/confirm", data=b"",
                                             headers={"Authorization": "Bearer " + TOKEN1, "Content-Type": "application/json"}, method="POST")
                with urllib.request.urlopen(req, timeout=15) as r:
                    checks.append(("/market/node-orders confirm", r.status))
            call("DELETE", "/market/listings/" + listing["listing_id"])
    status, n = call("POST", "/node-catalog", {"slug": "smoke_node", "title": "Smoke Node"})
    checks.append(("/node-catalog POST", status))
    call("DELETE", "/node-catalog/u.sases_199btdll.smoke_node")
    print(json.dumps(checks, ensure_ascii=False, indent=1))
    return 0 if all(s == 200 for _, s in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
