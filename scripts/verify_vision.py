"""Verify an image can reach a vision-capable API model. Dry-run by default."""
from __future__ import annotations

import argparse
import asyncio
import base64
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# 1x1 transparent PNG
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--model-id", default="")
    args = parser.parse_args()
    from core.db import db_cursor
    with db_cursor() as cur:
        if args.model_id:
            cur.execute("SELECT * FROM model_configs WHERE id=?", (args.model_id,))
        else:
            cur.execute("SELECT * FROM model_configs WHERE model_type='api' "
                        "AND provider IN ('deepseek','openai','moonshot','zhipu') ORDER BY id DESC LIMIT 1")
        row = cur.fetchone()
    if not row:
        print({"ok": False, "reason": "no openai/moonshot api model configured"})
        return 1
    model = dict(row)
    print({"model": model.get("name"), "provider": model.get("provider"),
           "model_name": model.get("model_name") or "(provider default)"})
    if not args.apply:
        print({"ok": True, "dry_run": True, "note": "use --apply to call the model"})
        return 0
    from core.services.message.model_call import call_model_with_config
    uri = "data:image/png;base64," + base64.b64encode(PNG).decode()
    try:
        reply = await call_model_with_config(
            model, "Describe this image in one short sentence.", image_url=uri)
        print({"ok": True, "reply": str(reply)[:300]})
        return 0
    except Exception as exc:
        print({"ok": False, "error": str(exc)[:500]})
        return 2


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
