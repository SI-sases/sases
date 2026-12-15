import os
import time
import uvicorn
from fastapi import Request
from fastapi.responses import JSONResponse, Response
from core.bootstrap import create_app
from core.dns_fallback import install_configured as _install_dns_fallbacks

_install_dns_fallbacks()

_t0 = time.time()
app = create_app()
print(f"[timing] create_app {time.time()-_t0:.1f}s", flush=True)
try:
    from pathlib import Path as _Path
    from core.db import init_db as _init_db
    from core.services.client_seed_service import ensure_seed as _ensure_seed
    _init_db()
    _seed_n = _ensure_seed(_Path(__file__).resolve().parent)
    print(f"[seed] client seed rows inserted: {_seed_n}", flush=True)
except Exception as _seed_exc:
    print(f"[seed] skipped: {_seed_exc}", flush=True)

_FORWARD = (os.environ.get("SASES_READ_FORWARD_URL", "") or ("http://10.0.0.1:8001" if os.environ.get("SASES_NODE_ID") == "node-A" else "")).rstrip("/")
_SKIP = ("/health", "/version", "/hive", "/static", "/docs", "/redoc", "/openapi", "/metrics")


@app.middleware("http")
async def forward_reads(request: Request, call_next):
    if not _FORWARD or request.method != "GET" or request.url.path.startswith(_SKIP):
        return await call_next(request)
    import httpx
    url = _FORWARD + request.url.path
    if request.url.query:
        url += "?" + request.url.query
    headers = {k: v for k, v in request.headers.items() if k.lower() not in ("host", "content-length", "connection")}
    try:
        async with httpx.AsyncClient(timeout=20, trust_env=False) as client:
            r = await client.get(url, headers=headers)
    except Exception as exc:
        return JSONResponse({"error": "read forward failed", "detail": str(exc)}, status_code=503)
    out = {k: v for k, v in r.headers.items() if k.lower() not in ("content-length", "transfer-encoding", "connection")}
    out["X-SASES-Forwarded"] = "1"
    return Response(content=r.content, status_code=r.status_code, headers=out, media_type=r.headers.get("content-type"))


if __name__ == "__main__":
    uvicorn.run("app_full:app", host="0.0.0.0", port=8001)
