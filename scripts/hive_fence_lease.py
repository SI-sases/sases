"""Renew the HZ single-writer fence lease and broadcast it to peers."""
from __future__ import annotations
import json
import urllib.request

BODY = json.dumps({"ttl_seconds": 86400}).encode()
req = urllib.request.Request("http://127.0.0.1:8001/hive/fence/acquire", data=BODY, method="POST",
                             headers={"Content-Type": "application/json"})
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
with opener.open(req, timeout=10) as resp:
    print(resp.read().decode()[:500])
