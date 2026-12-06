"""Launcher-side update check. Reads client config and applies if newer."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def manifest_url() -> str:
    env = os.environ.get("SASES_CLIENT_UPDATE_URL", "").strip()
    if env:
        return env
    for name in ("client_config.json", "launcher_config.json"):
        try:
            data = json.loads((ROOT / name).read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        url = str(data.get("update_manifest_url") or "")
        if url:
            return url
        base = str(data.get("base_url") or "").rstrip("/")
        if base:
            return base + "/static/downloads/client_version.json"
    return ""


def main() -> int:
    url = manifest_url()
    if not url:
        print(json.dumps({"updated": False, "reason": "no_update_url"}, ensure_ascii=False))
        return 0
    try:
        from scripts.client_updater import check_and_apply
        result = check_and_apply(str(ROOT), [url])
        print(json.dumps(result, ensure_ascii=False))
    except Exception as exc:
        print(json.dumps({"updated": False, "error": str(exc)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
