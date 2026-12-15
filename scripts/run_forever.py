# scripts/run_forever.py
import os
import sys
import json
import logging
import socket
import subprocess
import time
import urllib.request

BOOT_VERBOSE = os.environ.get("SASES_BOOT_VERBOSE", "").lower() in ("1", "true", "yes", "on")


def boot(message: str) -> None:
    print(f"[boot {time.strftime('%H:%M:%S')}] {message}", flush=True)


if os.environ.get("SASES_ENABLE_LOCAL_EMBEDDING") != "1":
    os.environ["SASES_DISABLE_LOCAL_EMBEDDING"] = "1"
    os.environ.setdefault("EMBEDDING_MODE", "api")
    boot("[wrapper] 本地 embedding 已禁用，走 API 模式")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.chdir(ROOT)

# Load .env before client_config so an explicit SASES_NODE_ID cannot be
# silently replaced by a stale client_config.json default.
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(ROOT, ".env"), override=False)
except Exception:
    pass

# Automatic, persistent node identity. No .env editing for normal users.
try:
    from core.services.node_identity_service import ensure_identity, ensure_client_config
    _identity = ensure_identity(ROOT)
    os.environ["SASES_NODE_ID"] = str(_identity["node_id"])
    ensure_client_config(ROOT)
except Exception:
    pass

# Per-install identity/config. Keeps app and client_ops_agent on the same node.
try:
    _cfg = json.loads(open(os.path.join(ROOT, "client_config.json"), encoding="utf-8-sig").read())
except Exception:
    _cfg = {}
if _cfg.get("node_id") and not os.environ.get("SASES_NODE_ID"):
    os.environ["SASES_NODE_ID"] = str(_cfg["node_id"])
if _cfg.get("role"):
    os.environ.setdefault("SASES_DESKTOP_ROLE", str(_cfg["role"]))
if _cfg.get("base_url"):
    os.environ.setdefault("SASES_BASE_URL", str(_cfg["base_url"]).rstrip("/"))
if os.path.exists(os.path.join(ROOT, "users.db")):
    os.environ.setdefault("SASES_DB_PATH", os.path.join(ROOT, "users.db"))

boot("[wrapper] root=" + ROOT)
boot("[wrapper] python=" + sys.executable)
boot("[wrapper] cwd=" + os.getcwd())

business_logger = logging.getLogger("business")
business_logger.setLevel(logging.INFO)
if not business_logger.handlers:
    fh = logging.FileHandler("sases.log", encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s - %(message)s"))
    business_logger.addHandler(fh)
    business_logger.propagate = False

_LOCK_HANDLE = None
if os.name == "nt":
    import msvcrt
    _lock_path = os.path.join(ROOT, "data", "run_forever.lock")
    os.makedirs(os.path.dirname(_lock_path), exist_ok=True)
    _LOCK_HANDLE = open(_lock_path, "a+")
    try:
        msvcrt.locking(_LOCK_HANDLE.fileno(), msvcrt.LK_NBLCK, 1)
        _LOCK_HANDLE.seek(0)
        _LOCK_HANDLE.truncate()
        _LOCK_HANDLE.write(str(os.getpid()))
        _LOCK_HANDLE.flush()
    except OSError:
        boot("[wrapper] another run_forever instance holds the lock")
        sys.exit(0)

PORT = int(os.environ.get("SASES_PORT", "8001"))
HOST = os.environ.get("SASES_HOST", "0.0.0.0")
RESTART_SIGNAL = os.path.join(ROOT, "restart_signal.txt")
RUNTIME_PORT_FILE = os.path.join(ROOT, "runtime_port.json")


def _port_free(port: int) -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def _is_sases(port: int) -> bool:
    try:
        req = urllib.request.Request("http://127.0.0.1:%d/version" % port)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=2) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return "schema_version" in data or "node_id" in data
    except Exception:
        return False


def _write_runtime_port(port: int, requested: int) -> None:
    with open(RUNTIME_PORT_FILE, "w", encoding="utf-8") as handle:
        json.dump({"port": port, "requested_port": requested, "pid": os.getpid(),
                   "started_at": time.strftime("%Y-%m-%dT%H:%M:%S")}, handle,
                  ensure_ascii=False, indent=2)


requested_port = PORT
if not _port_free(PORT):
    if _is_sases(PORT):
        boot("[wrapper] SASES already running on %d, reuse it" % PORT)
        _write_runtime_port(PORT, requested_port)
        sys.exit(0)
    for candidate in range(PORT + 1, PORT + 11):
        if _port_free(candidate):
            PORT = candidate
            boot("[wrapper] port %d busy, fallback to %d" % (requested_port, PORT))
            break
    else:
        boot("[wrapper] no free port in fallback range")
        sys.exit(1)

_write_runtime_port(PORT, requested_port)

def _start_builtin_node_agent():
    """Start the hidden Link agent when this install is a remote node."""
    try:
        cfg = {}
        cfg_path = os.path.join(ROOT, "client_config.json")
        if os.path.exists(cfg_path):
            cfg = json.loads(open(cfg_path, encoding="utf-8-sig").read())
        remote = str(cfg.get("role") or "").lower() in ("remote", "node") or os.environ.get("SASES_REMOTE_NODE") == "1"
        if not remote:
            return
        token = os.environ.get("SASES_LINK_TOKEN", "").strip()
        if not token and not os.path.exists(os.path.join(ROOT, "data", "link_hub.token")):
            env_path = os.path.join(ROOT, ".env")
            try:
                with open(env_path, encoding="utf-8-sig") as handle:
                    for line in handle:
                        if line.strip().startswith("SASES_LINK_TOKEN="):
                            token = line.split("=", 1)[1].strip().strip('"').strip("'")
                            break
            except OSError:
                pass
        if not token and not os.path.exists(os.path.join(ROOT, "data", "link_hub.token")):
            return
        pythonw = os.path.join(ROOT, "python-embed", "pythonw.exe")
        exe = pythonw if os.path.exists(pythonw) else sys.executable
        flags = 0x08000000 if os.name == "nt" else 0
        subprocess.Popen([exe, os.path.join(ROOT, "scripts", "link_agent.py")], cwd=ROOT,
                         creationflags=flags, close_fds=True)
        boot("[wrapper] built-in node agent started")
    except Exception as exc:
        boot("[wrapper] node agent start failed: " + str(exc))


def _start_remote_ops_agent():
    """Start the built-in Remote Ops agent for explicitly enabled clients."""
    try:
        marker = os.path.join(ROOT, "data", "remote_ops.enabled")
        if not os.path.exists(marker):
            return
        identity_path = os.path.join(ROOT, "node_identity.json")
        if not os.path.exists(identity_path):
            return
        identity = json.loads(open(identity_path, encoding="utf-8-sig").read())
        if not identity.get("manifest"):
            return
        base_url = ""
        cfg_path = os.path.join(ROOT, "client_config.json")
        if os.path.exists(cfg_path):
            cfg = json.loads(open(cfg_path, encoding="utf-8-sig").read())
            base_url = str(cfg.get("base_url") or cfg.get("master_url") or "").strip()
        base_url = os.environ.get("SASES_BASE_URL") or base_url
        env = os.environ.copy()
        if base_url:
            env["SASES_BASE_URL"] = base_url.rstrip("/")
        pythonw = os.path.join(ROOT, "python-embed", "pythonw.exe")
        exe = pythonw if os.path.exists(pythonw) else sys.executable
        flags = 0x08000000 if os.name == "nt" else 0
        subprocess.Popen([exe, os.path.join(ROOT, "scripts", "client_ops_agent.py")],
                         cwd=ROOT, env=env, creationflags=flags, close_fds=True)
        boot("[wrapper] built-in Remote Ops agent started")
    except Exception as exc:
        boot("[wrapper] Remote Ops agent start failed: " + str(exc))


if __name__ == "__main__":
    _start_builtin_node_agent()
    _start_remote_ops_agent()
    restart_count = 0
    while True:
        boot("[wrapper] starting uvicorn on " + HOST + ":" + str(PORT) + " (restart#" + str(restart_count) + ")")
        try:
            proc = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "app_full:app", "--host", HOST, "--port", str(PORT), "--log-level", "warning", "--no-access-log"],
                cwd=ROOT,
                env={**os.environ, "SASES_SUPERVISED": "1"}
            )
            returncode = proc.wait()
        except KeyboardInterrupt:
            boot("[wrapper] KeyboardInterrupt, terminating uvicorn")
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            break

        if os.path.exists(RESTART_SIGNAL):
            try:
                os.remove(RESTART_SIGNAL)
                boot("[wrapper] restart_signal detected and cleared, restarting")
            except Exception as e:
                boot("[wrapper] failed to clear restart_signal: " + str(e))
        else:
            boot("[wrapper] uvicorn exited with code " + str(returncode) + " (no restart_signal)")

        if returncode == 0:
            restart_count += 1
            if restart_count > 50:
                boot("[wrapper] too many restarts (50), giving up")
                break
            time.sleep(1)
            continue
        else:
            boot("[wrapper] nonzero exit code, stopping")
            break
