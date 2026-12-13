"""Check that an old client DB upgrades in place on a disposable copy."""
from __future__ import annotations

import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
SRC = ROOT / "users.db"


def main() -> int:
    if not SRC.is_file():
        print("source db missing")
        return 1
    fd, tmp = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    shutil.copy2(SRC, tmp)
    try:
        con = sqlite3.connect(tmp)
        cols = [r[1] for r in con.execute("PRAGMA table_info(messages)")]
        if "references_json" in cols:
            con.execute("ALTER TABLE messages DROP COLUMN references_json")
        con.execute("DROP TABLE IF EXISTS node_artifacts")
        con.execute("DROP TABLE IF EXISTS node_jobs")
        con.commit()
        con.close()

        os.environ["SASES_DB_PATH"] = tmp
        from core import db
        db.init_db()
        from core.services import node_job_service, node_chat_service
        node_job_service.ensure_schema()
        node_chat_service.ensure_schema()

        con = sqlite3.connect(tmp)
        cols = [r[1] for r in con.execute("PRAGMA table_info(messages)")]
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        checks = {
            "messages.references_json": "references_json" in cols,
            "node_artifacts": "node_artifacts" in tables,
            "node_jobs": "node_jobs" in tables,
        }
        con.close()
        for name, ok in checks.items():
            print(("ok   " if ok else "FAIL ") + name)
        return 0 if all(checks.values()) else 1
    finally:
        try:
            os.remove(tmp)
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
