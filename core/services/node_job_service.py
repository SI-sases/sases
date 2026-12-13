"""Shared node jobs and artifacts. One table set for all domains."""
from __future__ import annotations

import hashlib
import json
import secrets
import time
from pathlib import Path

from core.db import db_cursor


def ensure_schema() -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS node_artifacts(
            artifact_id TEXT PRIMARY KEY, graph_uid TEXT NOT NULL DEFAULT '', node_id TEXT NOT NULL DEFAULT '',
            user_id INTEGER NOT NULL DEFAULT 0, kind TEXT NOT NULL DEFAULT 'file', format TEXT NOT NULL DEFAULT '',
            path TEXT NOT NULL DEFAULT '', hash TEXT NOT NULL DEFAULT '', bytes INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL)""")
        cur.execute("""CREATE TABLE IF NOT EXISTS node_jobs(
            job_id TEXT PRIMARY KEY, graph_uid TEXT NOT NULL DEFAULT '', node_id TEXT NOT NULL DEFAULT '',
            user_id INTEGER NOT NULL DEFAULT 0, capability TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'queued',
            progress INTEGER NOT NULL DEFAULT 0, external_ref TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL, finished_at TEXT NOT NULL DEFAULT '')""")


def _hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def register_file(path: str, graph_uid: str = '', node_id: str = '', user_id: int = 0,
                  kind: str = 'geometry', fmt: str = '') -> dict:
    ensure_schema()
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(path)
    aid = 'art_' + secrets.token_hex(8)
    ext = (fmt or p.suffix.lstrip('.')).lower()
    row = {'artifact_id': aid, 'graph_uid': graph_uid, 'node_id': node_id, 'user_id': int(user_id),
           'kind': kind, 'format': ext, 'path': str(p), 'hash': _hash(p), 'bytes': p.stat().st_size,
           'created_at': time.strftime('%Y-%m-%dT%H:%M:%S')}
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO node_artifacts(artifact_id,graph_uid,node_id,user_id,kind,format,path,hash,bytes,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (aid, graph_uid, node_id, row['user_id'], kind, ext, str(p), row['hash'], row['bytes'], row['created_at']))
    return row


def list_artifacts(graph_uid: str) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_artifacts WHERE graph_uid=? ORDER BY created_at DESC", (graph_uid,))
        return [dict(r) for r in cur.fetchall()]


def get_artifact(artifact_id: str) -> dict | None:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_artifacts WHERE artifact_id=?", (artifact_id,))
        r = cur.fetchone()
        return dict(r) if r else None


def create_job(graph_uid: str, node_id: str, capability: str, user_id: int = 0) -> dict:
    ensure_schema()
    jid = 'job_' + secrets.token_hex(8)
    now = time.strftime('%Y-%m-%dT%H:%M:%S')
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO node_jobs(job_id,graph_uid,node_id,user_id,capability,status,created_at) VALUES(?,?,?,?,?,?,?)",
                    (jid, graph_uid, node_id, int(user_id), capability, 'queued', now))
    return {'job_id': jid, 'status': 'queued', 'capability': capability, 'created_at': now}


def update_job(job_id: str, status: str = '', progress: int | None = None, external_ref: str = '', error: str = '') -> dict:
    ensure_schema()
    sets, vals = [], []
    if status:
        sets.append('status=?'); vals.append(status)
        if status in ('succeeded', 'failed', 'cancelled'):
            sets.append('finished_at=?'); vals.append(time.strftime('%Y-%m-%dT%H:%M:%S'))
    if progress is not None:
        sets.append('progress=?'); vals.append(max(0, min(100, int(progress))))
    if external_ref:
        sets.append('external_ref=?'); vals.append(external_ref)
    if error:
        sets.append('error=?'); vals.append(error[:500])
    if sets:
        vals.append(job_id)
        with db_cursor(commit=True) as cur:
            cur.execute('UPDATE node_jobs SET ' + ','.join(sets) + ' WHERE job_id=?', tuple(vals))
    with db_cursor() as cur:
        cur.execute('SELECT * FROM node_jobs WHERE job_id=?', (job_id,))
        r = cur.fetchone()
        return dict(r) if r else {}


def get_job(job_id: str) -> dict | None:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_jobs WHERE job_id=?", (job_id,))
        r = cur.fetchone()
        return dict(r) if r else None


def list_jobs(graph_uid: str) -> list[dict]:
    ensure_schema()
    with db_cursor() as cur:
        cur.execute("SELECT * FROM node_jobs WHERE graph_uid=? ORDER BY created_at DESC", (graph_uid,))
        return [dict(r) for r in cur.fetchall()]


def cancel_job(job_id: str) -> dict:
    job = get_job(job_id)
    if not job:
        raise KeyError("job not found")
    if job.get("status") not in ("queued", "running", "waiting_external"):
        raise ValueError("job cannot be cancelled")
    return update_job(job_id, status="cancelled")
