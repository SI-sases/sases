"""Local-only HTTP control surface for the main AGI.

The main AGI is a separate process from the SASES service.  This server binds
to loopback and is intentionally tiny: health, observe, event ingestion.
"""
from __future__ import annotations

import json
import os
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .protocol import Message
from .runtime import MainAGI

HOST = os.environ.get("SASES_AGI_BIND", "127.0.0.1")
PORT = int(os.environ.get("SASES_AGI_PORT", "8099"))
TOKEN_FILE = Path(os.environ.get("SASES_AGI_TOKEN_FILE", str(Path("data") / "agi.token")))


def _load_token() -> str:
    token = os.environ.get("SASES_AGI_TOKEN", "").strip()
    if token:
        return token
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    if TOKEN_FILE.exists():
        return TOKEN_FILE.read_text(encoding="utf-8").strip()
    token = secrets.token_hex(24)
    TOKEN_FILE.write_text(token, encoding="utf-8")
    try:
        os.chmod(TOKEN_FILE, 0o600)
    except OSError:
        pass
    return token


class Handler(BaseHTTPRequestHandler):
    agi: MainAGI
    token: str

    def _send(self, code: int, payload: dict) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _auth(self) -> bool:
        return self.headers.get("X-SASES-AGI-Token", "") == self.token

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/health":
            self._send(200, {"ok": True, "service": "main-agi", "db": self.agi.db_path})
            return
        if not self._auth():
            self._send(401, {"error": "unauthorized"})
            return
        from . import routes_approvals, routes_core, routes_extra, routes_misc, routes_worker
        if routes_extra.handle_get(self, self.path):
            return
        if routes_core.handle_get(self, self.path):
            return
        if routes_misc.handle_get(self, self.path):
            return
        if routes_worker.handle_get(self, self.path):
            return
        if routes_approvals.handle_get(self, self.path):
            return
        if self.path.startswith("/approvals/approved"):
            from . import approvals
            import sqlite3
            conn = sqlite3.connect(self.agi.db_path)
            try:
                self._send(200, {"approvals": approvals.list_by_status(conn, "allow")})
            finally:
                conn.close()
            return
        if self.path.startswith("/local-worker/status"):
            from . import worker
            import sqlite3
            conn = sqlite3.connect(self.agi.db_path)
            try:
                rows = [w for w in worker.status(conn) if str(w.get("owner") or "").startswith("local")]
                self._send(200, {"workers": rows})
            finally:
                conn.close()
            return
        if self.path.startswith("/worker/status"):
            from . import worker
            import sqlite3
            conn = sqlite3.connect(self.agi.db_path)
            try:
                self._send(200, {"workers": worker.status(conn)})
            finally:
                conn.close()
            return
        self._send(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if not self._auth():
            self._send(401, {"error": "unauthorized"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            from . import routes_extra
            if routes_extra.handle_post(self, self.path, body):
                return
            from . import routes_approvals, routes_core, routes_events, routes_misc, routes_worker
            if routes_core.handle_post(self, self.path, body):
                return
            if routes_misc.handle_post(self, self.path, body):
                return
            if routes_worker.handle_post(self, self.path, body):
                return
            if routes_events.handle_post(self, self.path, body):
                return
            if routes_approvals.handle_post(self, self.path, body):
                return
            from . import routes_agents_post, routes_ask
            if routes_agents_post.handle_post(self, self.path, body):
                return
            if routes_ask.handle_post(self, self.path, body):
                return
            if self.path == "/incidents":
                from . import incidents
                import sqlite3
                conn = sqlite3.connect(self.agi.db_path)
                try:
                    incident_id = incidents.create(
                        conn, str(body.get("agent_id") or ""), str(body.get("node_id") or "local"),
                        str(body.get("goal") or ""), str(body.get("error") or ""),
                        str(body.get("trace_id") or ""), body.get("signal") or {})
                    self._send(200, {"ok": True, "incident_id": incident_id})
                finally:
                    conn.close()
                return
            self._send(404, {"error": "not found"})
        except Exception as exc:  # noqa: BLE001
            self._send(400, {"error": f"{type(exc).__name__}: {exc}"})

    def log_message(self, fmt: str, *args) -> None:
        return


def serve() -> None:
    token = _load_token()
    Handler.token = token
    Handler.agi = MainAGI()
    print(json.dumps({"service": "main-agi", "bind": HOST, "port": PORT,
                      "db": Handler.agi.db_path, "token_file": str(TOKEN_FILE)}), flush=True)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()


if __name__ == "__main__":
    serve()
