#!/usr/bin/env python3
"""SASES remote operations agent.

Runs on the client, polls the server for allowlisted operations, executes them
locally and posts the result.  It never accepts arbitrary shell commands.
"""
from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import webbrowser
import sys
import time

import httpx

_HTTP = httpx.Client(trust_env=False, timeout=30)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

BASE_URL = os.environ.get("SASES_BASE_URL", "http://127.0.0.1:8001").rstrip("/")
LOCAL_BASE_URL = os.environ.get("SASES_LOCAL_URL", "http://127.0.0.1:8001").rstrip("/")
IDENTITY = os.path.join(ROOT, "node_identity.json")
LOCK = os.path.join(ROOT, ".ops_agent.lock")
ONCE = os.environ.get("SASES_OPS_AGENT_ONCE", "").lower() in ("1", "true", "yes")


def _acquire_lock() -> bool:
    if os.path.exists(LOCK):
        try:
            if time.time() - os.path.getmtime(LOCK) < 120:
                return False
        except OSError:
            pass
    with open(LOCK, "w", encoding="utf-8") as handle:
        handle.write(str(os.getpid()))
    return True


def _release_lock() -> None:
    try:
        os.remove(LOCK)
    except OSError:
        pass


def _identity() -> dict:
    with open(IDENTITY, encoding="utf-8-sig") as handle:
        return json.load(handle)


def _headers(identity: dict) -> dict:
    return {
        "X-SASES-Node-Manifest": identity.get("manifest", ""),
        "Content-Type": "application/json",
    }


def _event(identity: dict, event_type: str, message: str = "", payload: dict | None = None) -> None:
    try:
        _HTTP.post(
            BASE_URL + "/client/ops/event",
            headers=_headers(identity),
            json={"node_id": identity.get("node_id"), "event_type": event_type,
                  "message": message, "payload": payload or {}},
            timeout=8,
        )
    except Exception:
        pass


def _telemetry(identity: dict, event_type: str, severity: str = "info", payload: dict | None = None) -> None:
    try:
        _HTTP.post(
            BASE_URL + "/telemetry/agent-event",
            headers=_headers(identity),
            json={"event_type": event_type, "device_id": identity.get("node_id"),
                  "severity": severity, "payload": payload or {}},
            timeout=8,
        )
    except Exception:
        pass


def _version() -> dict:
    try:
        resp = _HTTP.get(LOCAL_BASE_URL + "/version", timeout=5)
        if not resp.content:
            return {"error": "empty version response", "status": resp.status_code}
        return resp.json()
    except Exception as exc:
        return {"error": str(exc)}


def _runtime_port() -> int | None:
    path = os.path.join(ROOT, "runtime_port.json")
    if not os.path.exists(path):
        return None
    try:
        return int(json.load(open(path, encoding="utf-8")).get("port"))
    except Exception:
        return None


def _wireguard_installed() -> bool:
    return os.path.isfile(os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "WireGuard", "wireguard.exe"))


def _refresh_identity() -> bool:
    try:
        from launcher.node_identity_store import refresh_manifest
        return refresh_manifest(ROOT, BASE_URL)
    except Exception as exc:
        print(f"[ops] manifest refresh failed: {exc}", flush=True)
        return False


def _wait_version(seconds: int = 180) -> dict:
    deadline = time.time() + seconds
    while time.time() < deadline:
        version = _version()
        if version.get("schema_version"):
            return version
        time.sleep(1)
    return _version()


def _start_client() -> dict:
    current = _version()
    if current.get("schema_version"):
        return {"already_running": True, "version": current, "port": _runtime_port()}
    subprocess.Popen(
        [sys.executable, os.path.join(ROOT, "scripts", "run_forever.py")],
        cwd=ROOT,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    version = _wait_version(180)
    return {"started": bool(version.get("schema_version")), "version": version, "port": _runtime_port()}


def _stop_client() -> dict:
    path = os.path.join(ROOT, "runtime_port.json")
    pid = None
    if os.path.exists(path):
        try:
            pid = int(json.load(open(path, encoding="utf-8")).get("pid"))
        except Exception:
            pid = None
    if pid:
        # Kill the run_forever parent and its uvicorn child together.
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], check=False)
        try:
            os.kill(pid, signal.SIGTERM)
        except Exception:
            pass
    return {"stopped": True, "pid": pid}


def _execute(action: str, payload: dict) -> dict:
    if action == "status":
        client_version = {}
        try:
            client_version = json.load(open(os.path.join(ROOT, "client_version.json"), encoding="utf-8"))
        except Exception:
            pass
        return {
            "version": _version(),
            "client_version": client_version,
            "port": _runtime_port(),
            "wireguard_installed": _wireguard_installed(),
            "agent_pid": os.getpid(),
        }

    if action == "update_client":
        from scripts.client_updater import check_and_apply
        manifest_url = str(payload.get("manifest_url") or "").strip()
        return check_and_apply(ROOT, urls=[manifest_url] if manifest_url else None)

    if action == "start_client":
        return _start_client()

    if action == "stop_client":
        return _stop_client()

    if action == "restart_client":
        stopped = _stop_client()
        time.sleep(2)
        started = _start_client()
        return {"stop": stopped, "start": started}

    if action in ("install_wireguard", "import_tunnel"):
        from launcher.wireguard_setup import ensure_wireguard
        config = payload.get("config_path") if action == "import_tunnel" else None
        return ensure_wireguard(ROOT, config)

    if action == "promotion.publish":
        campaign_id = str(payload.get("campaign_id") or "")
        region = str(payload.get("region") or os.environ.get("SASES_NODE_ID") or "")
        if not campaign_id:
            raise ValueError("campaign_id required")
        out_dir = os.path.join(ROOT, "data", "promotions")
        os.makedirs(out_dir, exist_ok=True)
        receipt = {
            "campaign_id": campaign_id,
            "region": region,
            "title": payload.get("title", ""),
            "content": payload.get("content", ""),
            "url": payload.get("url", ""),
            "delivered": True,
            "published_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
        with open(os.path.join(out_dir, campaign_id + ".json"), "w", encoding="utf-8") as handle:
            json.dump(receipt, handle, ensure_ascii=False, indent=2)
        return receipt
    if action == "promotion.metrics":
        return {"campaign_id": payload.get("campaign_id"), "region": payload.get("region"), "impressions": 0, "clicks": 0, "delivered": True}

    if action == "target_identity":
        identity = _identity()
        role = str(payload.get("role") or os.environ.get("SASES_DESKTOP_ROLE") or "remote")
        return {
            "role": role,
            "node_id": identity.get("node_id") or "unknown",
            "host": socket.gethostname(),
            "manifest": identity.get("manifest", ""),
            "agent_pid": os.getpid(),
        }

    if action == "show_target_marker":
        identity = _identity()
        role = str(payload.get("role") or os.environ.get("SASES_DESKTOP_ROLE") or "remote")
        node_id = str(payload.get("node_id") or identity.get("node_id") or "unknown")
        nonce = str(payload.get("nonce") or "")
        host = socket.gethostname()
        url = (BASE_URL + "/static/target.html?role=" + role + "&node_id=" + node_id +
               "&nonce=" + nonce + "&host=" + host)
        webbrowser.open(url)
        return {"ok": True, "url": url, "role": role, "node_id": node_id, "host": host, "nonce": nonce}


    if action == "scheduled_debug":
        task_id = str(payload.get("task_id") or "")
        if not task_id:
            raise ValueError("task_id required")
        from core.services import scheduled_task_service
        from core.db import DB_PATH
        task = scheduled_task_service.get_task(task_id)
        runs = scheduled_task_service.list_runs(task_id, (task or {}).get("user_id")) if task else []
        return {"db_path": DB_PATH, "task": task, "runs": runs}


    if action == "scheduled_run":
        task_id = str(payload.get("task_id") or "")
        if not task_id:
            raise ValueError("task_id required")
        import asyncio
        from core.services import scheduled_task_service
        task = scheduled_task_service.get_task(task_id)
        if not task:
            return {"ok": False, "error": "task_not_found", "task_id": task_id}
        result = asyncio.run(scheduled_task_service.execute_task(task))
        return {"ok": bool(result.get("ok")), "task_id": task_id, "result": result}


    if action == "scheduled_create":
        from core.services import scheduled_task_service
        task_id = scheduled_task_service.create_task(
            user_id=int(payload.get("user_id") or 1),
            name=str(payload.get("name") or "client-check"),
            cron_expr=str(payload.get("cron_expr") or "0 9 * * *"),
            task_template=str(payload.get("task_template") or "回复OK"),
            conversation_id=int(payload.get("conversation_id") or 0),
            supervisor_id=str(payload.get("supervisor_id") or ""),
            target_type=str(payload.get("target_type") or "conversation"),
        )
        return {"ok": True, "task_id": task_id}

    if action == "main_agi_task":
        import asyncio
        from core.services import agent_loop
        goal = str(payload.get("goal") or "").strip()
        if not goal:
            raise ValueError("goal required")
        user_id = int(payload.get("user_id") or 1)
        conversation_id = int(payload.get("conversation_id") or 0)
        # A fresh remote install may have no users yet. Provision a local
        # service account before asking work_service for a conversation.
        from core.db import db_cursor
        with db_cursor(commit=True) as _cur:
            _row = _cur.execute("SELECT id FROM users WHERE id=?", (user_id,)).fetchone()
            if not _row:
                _name = str(payload.get("username") or ("remote-agi-%s" % user_id))
                _existing = _cur.execute("SELECT id FROM users WHERE username=?", (_name,)).fetchone()
                if _existing:
                    user_id = int(_existing["id"] if isinstance(_existing, dict) else _existing[0])
                else:
                    _cur.execute(
                        "INSERT INTO users(username,password_hash,created_at) VALUES(?,?,CURRENT_TIMESTAMP)",
                        (_name, ""),
                    )
                    user_id = int(_cur.lastrowid)
        if conversation_id <= 0:
            from core.services.work_service import create_conversation_if_needed
            conversation_id = int(create_conversation_if_needed(user_id, None))
        max_steps = max(1, min(int(payload.get("max_steps") or 8), 20))
        result = asyncio.run(agent_loop.run(
            user_id, conversation_id, goal,
            max_steps=max_steps, supervisor_id="__main_agi__",
        ))
        return {"ok": True, "result": result}

    if action == "capture_screen":
        from core.harness_loader import load_harness_modules
        modules = load_harness_modules(os.path.join(ROOT, "harness_modules"))
        params = dict(payload or {})
        params.setdefault("save_path", os.path.join(ROOT, "data", "screenshots", "remote.png"))
        return modules["screen_capture"]["run_fn"](params)

    if action == "node_graphs_status":
        from core.db import DB_PATH, db_cursor
        out = {"db_path": DB_PATH, "graphs": [], "users": []}
        with db_cursor() as cur:
            try:
                rows = cur.execute("SELECT graph_uid,name,status,version,owner_sases_id,graph_json FROM node_graphs ORDER BY id DESC").fetchall()
                for row in rows:
                    item = dict(row)
                    try:
                        import json as _json
                        gg = _json.loads(item.get("graph_json") or "{}")
                        item["node_count"] = len(gg.get("nodes") or [])
                        item["edge_count"] = len(gg.get("edges") or [])
                        item["nodes"] = [{"id": n.get("id"), "node_type": n.get("node_type"),
                                          "x": n.get("x"), "y": n.get("y"), "wisdom_visible": n.get("wisdom_visible")}
                                         for n in (gg.get("nodes") or [])[:20]]
                    except Exception as exc:
                        item["graph_error"] = str(exc)
                    item.pop("graph_json", None)
                    out["graphs"].append(item)
            except Exception as exc:
                out["graphs_error"] = str(exc)
            try:
                rows = cur.execute("SELECT id,username,sases_id,is_admin FROM users ORDER BY id").fetchall()
                out["users"] = [dict(r) for r in rows]
            except Exception as exc:
                out["users_error"] = str(exc)
        out["node_graphs_count"] = len(out["graphs"])
        return out

    return {"error": f"unsupported action: {action}"}


def main() -> int:
    if not _acquire_lock():
        print("[ops] another agent is running", flush=True)
        return 0
    _announced = False
    try:
        while True:
            try:
                identity = _identity()
                if not _announced:
                    _event(identity, "agent_started", "client_ops_agent polling")
                    _telemetry(identity, "agent_started")
                    _announced = True
                response = _HTTP.post(
                    BASE_URL + "/client/ops/claim",
                    headers=_headers(identity),
                    json={"node_id": identity.get("node_id")},
                    timeout=10,
                )
                response.raise_for_status()
                operation = response.json().get("operation")
                if operation:
                    try:
                        result = _execute(operation["action"], operation.get("payload") or {})
                        status = "done"
                    except Exception as exc:
                        result = {"error": str(exc)}
                        status = "failed"
                    _HTTP.post(
                        BASE_URL + "/client/ops/result",
                        headers=_headers(identity),
                        json={"id": operation["id"], "status": status, "result": result},
                        timeout=20,
                    ).raise_for_status()
                    print(f"[ops] {operation['id']} {operation['action']} -> {status}", flush=True)
                    _event(identity, "operation_" + status, operation["action"], {"id": operation["id"]})
                    _telemetry(identity, "operation_" + status, "info" if status == "done" else "error", {"id": operation["id"], "action": operation["action"]})
                control = _HTTP.post(
                    BASE_URL + "/control/claim",
                    headers=_headers(identity),
                    json={"node_id": identity.get("node_id")},
                    timeout=10,
                )
                if control.status_code == 200:
                    command = control.json().get("command")
                    if command:
                        try:
                            result = _execute(command["action"], command.get("payload") or {})
                            status = "done"
                        except Exception as exc:
                            result = {"error": str(exc)}
                            status = "failed"
                        _HTTP.post(
                            BASE_URL + "/control/result",
                            headers=_headers(identity),
                            json={"id": command["id"], "status": status, "result": result},
                            timeout=20,
                        )
                        _event(identity, "control_" + status, command["action"], {"id": command["id"]})
                        _telemetry(identity, "control_" + status, "info" if status == "done" else "error", {"id": command["id"], "action": command["action"]})
                        print(f"[control] {command['id']} {command['action']} -> {status}", flush=True)
            except Exception as exc:
                text = str(exc)
                if "401" in text or "manifest" in text.lower() or "unauthorized" in text.lower():
                    _refresh_identity()
                print(f"[ops] poll failed: {exc}", flush=True)
            if ONCE:
                return 0
            time.sleep(5)
    finally:
        _release_lock()


if __name__ == "__main__":
    raise SystemExit(main())
