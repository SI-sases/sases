"""Migrate SASES hq97 schema without editing the server by hand.

Usage:
  python scripts/migrate_schema.py --db /data/users.db

Creates identity_avatars and voice_sessions, copies legacy avatars, and keeps
the old tables for rollback.
"""
from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    args = parser.parse_args()
    path = Path(args.db)
    if not path.exists():
        raise SystemExit(f"db not found: {path}")
    conn = sqlite3.connect(str(path))
    row = conn.execute("SELECT type FROM sqlite_master WHERE name='identity_avatars'").fetchone()
    if row and row[0] == "view":
        conn.execute("DROP VIEW identity_avatars")
    conn.execute("CREATE TABLE IF NOT EXISTS user_avatars (user_id INTEGER PRIMARY KEY, url TEXT, hash TEXT, updated_at TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS user_ai_avatars (user_id INTEGER PRIMARY KEY, url TEXT, hash TEXT, updated_at TEXT)")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS identity_avatars ("
        "identity_type TEXT NOT NULL, identity_id INTEGER NOT NULL, url TEXT, hash TEXT, updated_at TEXT, "
        "PRIMARY KEY(identity_type, identity_id))")
    conn.execute(
        "INSERT OR IGNORE INTO identity_avatars(identity_type,identity_id,url,hash,updated_at) "
        "SELECT 'user',user_id,url,hash,updated_at FROM user_avatars")
    conn.execute(
        "INSERT OR IGNORE INTO identity_avatars(identity_type,identity_id,url,hash,updated_at) "
        "SELECT 'ai',user_id,url,hash,updated_at FROM user_ai_avatars")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS voice_sessions ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, conversation_id INTEGER, "
        "mode TEXT, provider TEXT, status TEXT, started_at INTEGER, ended_at INTEGER)")
    conn.commit()
    counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ("identity_avatars", "voice_sessions", "user_avatars", "user_ai_avatars")}
    conn.close()
    print(counts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
