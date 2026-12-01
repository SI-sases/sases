from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt

from ..auth_service import SECRET_KEY

router = APIRouter(prefix="/system", tags=["system"])
security = HTTPBearer(auto_error=False)


def _user(credentials: HTTPAuthorizationCredentials | None = Depends(security)) -> int:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        return int(jwt.decode(credentials.credentials, SECRET_KEY, algorithms=["HS256"]).get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")


@router.post("/restart")
async def restart(_: int = Depends(_user)):
    root = Path(__file__).resolve().parents[2]
    try:
        (root / "restart_signal.txt").write_text("restart", encoding="utf-8")
    except Exception:
        pass
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    if os.environ.get("SASES_SUPERVISED") == "1":
        # run_forever owns the process and will restart on the signal.
        pass
    else:
        subprocess.Popen(
            [sys.executable, str(root / "scripts" / "self_restart.py")],
            cwd=str(root), close_fds=True, creationflags=flags,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    asyncio.get_running_loop().call_later(1.5, os._exit, 0)
    return {"ok": True, "restarting": True}
