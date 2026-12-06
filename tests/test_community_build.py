import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_community_does_not_register_credit_routes():
    env = dict(os.environ)
    env["SASES_EDITION"] = "community"
    env["PYTHONIOENCODING"] = "utf-8"
    code = (
        "from core.bootstrap import create_app;"
        "app=create_app();"
        "print(any(getattr(r,'path','') == '/credits' or getattr(r,'path','').startswith('/credits/') for r in app.routes))"
    )
    out = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT), env=env,
                         capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
    assert out.returncode == 0, out.stderr[-2000:]
    assert out.stdout.strip().endswith("False"), out.stdout[-1000:]




def test_community_blocks_hive_and_transfer_routes():
    env = dict(os.environ)
    env["SASES_EDITION"] = "community"
    env["PYTHONIOENCODING"] = "utf-8"
    code = (
        "from fastapi.testclient import TestClient;"
        "from core.bootstrap import create_app;"
        "c=TestClient(create_app());"
        "print([c.get(p).status_code for p in ['/hive/fence','/transfer','/anchor/verify','/settlement/verify']])"
    )
    out = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT), env=env,
                         capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
    assert out.returncode == 0, out.stderr[-2000:]
    assert out.stdout.strip().endswith("[404, 404, 404, 404]"), out.stdout[-1000:]
