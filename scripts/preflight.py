"""Deployment preflight: fail before traffic switches."""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(os.environ.get("SASES_REPO_ROOT", ".")).resolve()
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
checks = []


def check(name: str, fn) -> None:
    try:
        ok, detail = fn()
    except Exception as exc:  # noqa: BLE001
        ok, detail = False, f"{type(exc).__name__}: {exc}"
    checks.append({"name": name, "ok": bool(ok), "detail": detail})


def deps() -> tuple[bool, str]:
    import PIL  # noqa: F401
    import numpy  # noqa: F401
    import onnxruntime  # noqa: F401
    return True, "pillow/numpy/onnxruntime"


def moderation() -> tuple[bool, str]:
    from core.services import avatar_moderation
    status = avatar_moderation.status()
    return bool(status.get("ready")), json.dumps(status)


def pytest_ready() -> tuple[bool, str]:
    import subprocess
    proc = subprocess.run([sys.executable, "-m", "pytest", "--version"],
                          capture_output=True, text=True, timeout=20)
    return proc.returncode == 0, (proc.stdout or proc.stderr).strip()[:120]


def health() -> tuple[bool, str]:
    url = os.environ.get("SASES_HEALTH_URL", "http://127.0.0.1:8001/health")
    with urllib.request.urlopen(url, timeout=5) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return bool(data.get("ok")), json.dumps(data.get("avatar_moderation") or {})


def main() -> int:
    check("python_deps", deps)
    if os.environ.get("SASES_AVATAR_MODERATION", "none") == "local":
        check("nsfw_model", moderation)
    if os.environ.get("SASES_PREFLIGHT_PYTEST", "1") == "1":
        check("pytest", pytest_ready)
    check("health", health)
    ok = all(c["ok"] for c in checks)
    print(json.dumps({"ok": ok, "checks": checks}, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
