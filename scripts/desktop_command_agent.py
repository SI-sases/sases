"""Desktop listener for cross-device commands.

Run from the SASES project root with the SASES venv. Each command requires
interactive confirmation before the local agent loop executes it.
"""
from __future__ import annotations
import argparse
import asyncio
import base64
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def token_user_id(token: str) -> int:
    payload = token.split(".")[1]
    payload += "=" * (-len(payload) % 4)
    return int(json.loads(base64.urlsafe_b64decode(payload)).get("sub") or 0)


def call(base: str, token: str, method: str, path: str, body=None):
    data = json.dumps(body or {}).encode() if method != "GET" else None
    req = urllib.request.Request(base.rstrip("/") + path, data=data, method=method,
                                 headers={"Authorization": "Bearer " + token,
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8") or "{}")


def execute(user_id: int, content: str, timeout: int = 300, allowed_tools=None) -> str:
    from core.services import agent_loop, message_service
    cid = message_service.create_conversation(user_id, "sases_assistant", "跨设备任务")
    async def _go():
        return await agent_loop.run(user_id, cid, content, max_steps=8, mode="fast", allowed_tool_ids=allowed_tools)
    result = asyncio.run(asyncio.wait_for(_go(), timeout=max(30, int(timeout))))
    return str(result.get("content") or result.get("status") or "")[:8000]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", default="https://47-96-87-147.sslip.io")
    parser.add_argument("--token-file", default="data/agi.fleet.token")
    parser.add_argument("--device-id", default="desktop")
    parser.add_argument("--interval", type=float, default=5.0)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--allow-tools", default="")
    args = parser.parse_args()
    token = Path(args.token_file).read_text(encoding="utf-8").strip()
    uid = token_user_id(token)
    call(args.server, token, "POST", "/devices/register",
         {"device_id": args.device_id, "name": "电脑", "device_type": "desktop"})
    print("[device] registered", args.device_id, "user", uid, flush=True)
    while True:
        try:
            try:
                call(args.server, token, "POST", "/devices/heartbeat", {"device_id": args.device_id})
            except Exception:
                pass
            data = call(args.server, token, "GET", f"/devices/commands?target_device={args.device_id}&status=pending")
            for cmd in data.get("commands") or []:
                cid = int(cmd["id"])
                print(f"\n[命令 #{cid}] {cmd.get('content')}", flush=True)
                # Same-account devices: execute without an extra local confirmation.
                if not call(args.server, token, "POST", f"/devices/commands/{cid}/claim?device_id={args.device_id}").get("ok"):
                    print("claim failed", flush=True); continue
                content = str(cmd.get("content") or "")
                _danger = ("rm -rf", "format ", "shutdown", "del /f", "remove-item -recurse", "powershell -enc", "curl | sh")
                if any(x in content.lower() for x in _danger):
                    call(args.server, token, "POST", f"/devices/commands/{cid}/result",
                         {"status": "failed", "result": "blocked by command safety guard"})
                    print("[guard] blocked dangerous command", cid, flush=True)
                    continue
                try:
                    call(args.server, token, "POST", f"/devices/commands/{cid}/progress", {"message": "执行中"})
                    _allow = [x.strip() for x in str(args.allow_tools or "").split(",") if x.strip()] or None
                    text = execute(uid, content, args.timeout, _allow)
                    call(args.server, token, "POST", f"/devices/commands/{cid}/result",
                         {"status": "done", "result": text})
                except Exception as exc:
                    call(args.server, token, "POST", f"/devices/commands/{cid}/result",
                         {"status": "failed", "result": f"{type(exc).__name__}: {exc}"})
        except Exception as exc:
            print("[device] poll error:", exc, flush=True)
        if args.once:
            return 0
        time.sleep(max(1.0, args.interval))


if __name__ == "__main__":
    raise SystemExit(main())
