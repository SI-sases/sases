"""Check that Hive nodes expose compatible schema/credit versions."""
from __future__ import annotations
import json
import sys
import urllib.request

DEFAULT = [
    "http://127.0.0.1:8001",
    "http://127.0.0.1:8001",
    "http://127.0.0.1:8001",
]


def fetch(url: str) -> dict:
    req = urllib.request.Request(url.rstrip("/") + "/version", headers={"Accept": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=8) as resp:
        return json.loads(resp.read().decode() or "{}")


def main() -> int:
    urls = sys.argv[1:] or DEFAULT
    rows = []
    for url in urls:
        try:
            v = fetch(url)
            rows.append({"url": url, "ok": True, "node_id": v.get("node_id"),
                         "commit": v.get("commit"), "schema_version": v.get("schema_version"),
                         "credit_protocol": v.get("credit_protocol")})
        except Exception as exc:
            rows.append({"url": url, "ok": False, "error": f"{type(exc).__name__}: {exc}"})
    print(json.dumps(rows, ensure_ascii=False))
    ok = [r for r in rows if r["ok"]]
    schemas = {r.get("schema_version") for r in ok}
    protocols = {r.get("credit_protocol") for r in ok}
    return 0 if len(ok) == len(rows) and len(schemas) == 1 and len(protocols) == 1 else 1


if __name__ == "__main__":
    raise SystemExit(main())
