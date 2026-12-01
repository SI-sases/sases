"""Wait for the old process to release 8001, then start run_forever again."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _busy(port: int = 8001) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def main() -> int:
    for _ in range(60):
        if not _busy():
            break
        time.sleep(0.5)
    else:
        return 0
    env = os.environ.copy()
    env.setdefault("SASES_PORT", "8001")
    log = ROOT / "data" / "self_restart.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as fh:
        subprocess.Popen(
            [sys.executable, str(ROOT / "scripts" / "run_forever.py")],
            cwd=str(ROOT), env=env, close_fds=True,
            stdout=fh, stderr=fh,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
