"""Core read-only HTTP handlers (observability)."""
from __future__ import annotations

import sqlite3

from . import observability


def handle_get(handler, path: str) -> bool:
    if path == "/observability":
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            handler._send(200, observability.summary(conn))
        finally:
            conn.close()
        return True
    if path == "/observability/agents":
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            handler._send(200, observability.agent_dashboard(conn))
        finally:
            conn.close()
        return True
    if path == "/observability/loops":
        conn = sqlite3.connect(handler.agi.db_path)
        try:
            handler._send(200, observability.loop_report(conn))
        finally:
            conn.close()
        return True
    return False
