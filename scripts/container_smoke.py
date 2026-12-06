"""Smoke checks that must pass inside the runtime container."""
from __future__ import annotations

import io
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image

from core.services import avatar_moderation


def main() -> int:
    result = {"ok": True, "checks": []}
    try:
        import app_full  # noqa: F401
        result["checks"].append({"name": "app_import", "ok": True})
    except Exception as exc:
        result["checks"].append({"name": "app_import", "ok": False, "error": str(exc)})
    try:
        import sqlite3
        conn = sqlite3.connect("/tmp/smoke.db")
        conn.execute("CREATE TABLE IF NOT EXISTS t (id INTEGER)")
        conn.execute("INSERT INTO t DEFAULT VALUES")
        conn.commit()
        conn.close()
        result["checks"].append({"name": "sqlite", "ok": True})
    except Exception as exc:
        result["checks"].append({"name": "sqlite", "ok": False, "error": str(exc)})
    from pathlib import Path
    result["checks"].append({"name": "static_manifest",
                             "ok": Path("/app/static_manifest.json").is_file()})
    if os.environ.get("SASES_AVATAR_MODERATION", "none") == "local":
        status = avatar_moderation.status()
        result["checks"].append({"name": "model", "ok": bool(status.get("ready")),
                                 "detail": status})
    if os.environ.get("SASES_AVATAR_MODERATION", "none") == "local":
        image = Image.new("RGB", (224, 224), (120, 160, 200))
        buf = io.BytesIO()
        image.save(buf, "JPEG")
        verdict = avatar_moderation.check(buf.getvalue())
        result["checks"].append({"name": "inference", "ok": bool(verdict.get("ok")),
                                 "label": verdict.get("label"), "score": verdict.get("score")})
    result["ok"] = all(c.get("ok") for c in result["checks"])
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
