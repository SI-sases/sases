"""Minimal local relay HTTP server (stdlib only)."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from agi import relay


class Handler(BaseHTTPRequestHandler):
    db = "data/feedback_relay.db"
    server_url = "http://127.0.0.1:8099"
    token = ""

    def _send(self, code, payload):
        data = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"ok": True, "service": "feedback-relay"})
        else:
            self._send(404, {"error": "not_found"})

    def do_POST(self):
        if self.path != "/feedback/report":
            self._send(404, {"error": "not_found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except json.JSONDecodeError:
            self._send(400, {"error": "invalid_json"})
            return
        conn = sqlite3.connect(self.db)
        try:
            result = relay.submit(conn, body)
            if self.token:
                result["forwarded"] = relay.forward(conn, self.server_url, self.token)
        finally:
            conn.close()
        self._send(202, result)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8098)
    parser.add_argument("--db", default="data/feedback_relay.db")
    parser.add_argument("--server", default=os.environ.get("SASES_AGI_URL", "http://127.0.0.1:8099"))
    parser.add_argument("--token", default=os.environ.get("SASES_AGI_TOKEN", ""))
    args = parser.parse_args()
    token = args.token
    if not token:
        try:
            from pathlib import Path
            token = Path("data/agi.fleet.token").read_text(encoding="utf-8").strip()
        except Exception:
            token = ""
    Handler.token = token
    Handler.db = args.db
    Handler.server_url = args.server

    def forward_loop():
        while True:
            if Handler.token:
                conn = sqlite3.connect(Handler.db)
                try:
                    relay.forward(conn, Handler.server_url, Handler.token)
                finally:
                    conn.close()
            time.sleep(30)

    threading.Thread(target=forward_loop, daemon=True).start()
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
