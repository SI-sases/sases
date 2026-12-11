"""Client-side enrollment, heartbeat, and feedback reporter."""
from __future__ import annotations

import argparse
import json
import os
import time
import urllib.request
from pathlib import Path

CONFIG = Path(os.environ.get("SASES_CLIENT_CONFIG", "data/client.json"))
RESULT_QUEUE = Path("data/client_command_results.jsonl")


def _call(server: str, method: str, path: str, body: dict | None = None,
          token: str = "") -> dict:
    data = json.dumps(body or {}).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-SASES-AGI-Token"] = token
    req = urllib.request.Request(server.rstrip("/") + path, data=data,
                                 method=method, headers=headers)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8") or "{}")


def load_config() -> dict:
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_config(data: dict) -> None:
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        os.chmod(CONFIG, 0o600)
    except OSError:
        pass


def enroll(server: str, code: str, client_id: str, node_id: str = "",
           version: str = "") -> dict:
    result = _call(server, "POST", "/clients/enroll",
                   {"enrollment_code": code, "client_id": client_id,
                    "node_id": node_id, "version": version})
    if result.get("ok"):
        save_config({"server": server, "client_id": result["client_id"],
                     "tenant_id": result["tenant_id"], "node_id": node_id,
                     "client_token": result["client_token"], "version": version})
    return result


def heartbeat(server: str, token: str, version: str = "") -> dict:
    return _call(server, "POST", "/clients/heartbeat",
                 {"client_token": token, "version": version}, token)


def report(server: str, token: str, message: str, severity: str = "high",
           correlation_id: str = "") -> dict:
    return _call(server, "POST", "/feedback/report",
                 {"message": message, "severity": severity,
                  "correlation_id": correlation_id}, token)


def _queue_result(command_id: int, result: dict) -> None:
    RESULT_QUEUE.parent.mkdir(parents=True, exist_ok=True)
    with RESULT_QUEUE.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"id": command_id, "result": result}, ensure_ascii=False) + "\n")


def _flush_results(server: str, token: str) -> None:
    if not RESULT_QUEUE.exists():
        return
    kept = []
    for line in RESULT_QUEUE.read_text(encoding="utf-8").splitlines():
        try:
            item = json.loads(line)
            _call(server, "POST", f"/clients/commands/{item['id']}/finish",
                  item["result"], token)
        except Exception:
            kept.append(line)
    RESULT_QUEUE.write_text("\n".join(kept) + ("\n" if kept else ""), encoding="utf-8")


def _status() -> dict:
    try:
        return json.loads(Path("client_version.json").read_text(encoding="utf-8"))
    except Exception:
        return {"version": ""}


def _restart_client() -> dict:
    import subprocess
    import sys
    port_file = Path("runtime_port.json")
    if port_file.exists():
        try:
            pid = int(json.loads(port_file.read_text(encoding="utf-8")).get("pid") or 0)
            if pid:
                subprocess.run(["taskkill", "/PID", str(pid), "/F"],
                               capture_output=True, timeout=10)
        except Exception:
            pass
    subprocess.Popen([sys.executable, str(Path("scripts/run_forever.py"))],
                     cwd=str(Path.cwd()),
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return {"ok": True, "action": "restart_client"}


def _update_client(payload: dict | None = None) -> dict:
    from scripts.client_updater import check_and_apply
    manifest_url = str((payload or {}).get("manifest_url") or "").strip()
    urls = [manifest_url] if manifest_url else None
    return check_and_apply(str(Path.cwd()), urls=urls)


def _execute(command: dict) -> dict:
    action = str(command.get("action"))
    if action == "status":
        return {"ok": True, "status": _status()}
    if action == "report":
        return {"ok": True, "action": "report"}
    if action == "restart_client":
        return _restart_client()
    if action == "update_client":
        return _update_client(command.get("payload") or {})
    return {"ok": False, "error": f"unsupported action: {action}"}


def once(server: str = "", health_url: str = "", auto: bool = False) -> dict:
    config = load_config()
    server = server or config.get("server") or os.environ.get("SASES_AGI_URL", "http://10.0.0.3:8099")
    token = str(config.get("client_token") or "")
    if not token and auto:
        code_file = Path("data/enrollment_code.txt")
        if code_file.exists():
            code = code_file.read_text(encoding="utf-8").strip()
            client_id = str(config.get("client_id") or os.environ.get("SASES_NODE_ID") or "client")
            node_id = str(config.get("node_id") or os.environ.get("SASES_NODE_ID") or "")
            enrolled = enroll(server, code, client_id, node_id, str(config.get("version") or ""))
            if enrolled.get("ok"):
                config = load_config()
                token = str(config.get("client_token") or "")
    if not token:
        return {"ok": False, "status": "not_enrolled"}
    version = str(config.get("version") or "")
    _flush_results(server, token)
    result = {"ok": True, "heartbeat": heartbeat(server, token, version)}
    try:
        commands = _call(server, "GET", "/clients/commands", token=token).get("commands") or []
    except Exception:
        commands = []
    for command in commands:
        executed = _execute(command)
        try:
            _call(server, "POST", f"/clients/commands/{command['id']}/finish",
                  executed, token)
        except Exception:
            _queue_result(int(command["id"]), executed)
        result.setdefault("commands", []).append({"action": command.get("action"),
                                                  "result": executed})
    if health_url:
        try:
            with urllib.request.urlopen(health_url, timeout=10) as resp:
                health = json.loads(resp.read().decode("utf-8") or "{}")
        except Exception as exc:
            health = {"ok": False, "error": str(exc)}
        if not health.get("ok"):
            node = str(config.get("node_id") or config.get("client_id") or "client")
            result["report"] = report(server, token,
                                      f"客户端 {node} 健康异常: {health.get('error') or health}",
                                      "critical", f"client:{node}:health")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", default="")
    parser.add_argument("--enroll-code", default="")
    parser.add_argument("--client-id", default="")
    parser.add_argument("--node-id", default=os.environ.get("SASES_NODE_ID", ""))
    parser.add_argument("--version", default="")
    parser.add_argument("--health-url", default="http://127.0.0.1:8001/health")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--auto", action="store_true")
    parser.add_argument("--interval", type=int, default=60)
    args = parser.parse_args()
    if args.enroll_code:
        result = enroll(args.server or "http://10.0.0.3:8099", args.enroll_code,
                        args.client_id or args.node_id or "client", args.node_id, args.version)
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result.get("ok") else 1
    while True:
        try:
            print(json.dumps(once(args.server, args.health_url, args.auto), ensure_ascii=False), flush=True)
        except Exception as exc:  # noqa: BLE001
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), flush=True)
        if args.once:
            return 0
        time.sleep(max(5, args.interval))


if __name__ == "__main__":
    raise SystemExit(main())
