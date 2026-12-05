"""Idempotent Hive event inbox/outbox foundation."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime

from ..db import db_cursor


def _ensure(cur):
    cur.execute("""CREATE TABLE IF NOT EXISTS hive_outbox (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_id TEXT NOT NULL UNIQUE,
        idempotency_key TEXT NOT NULL UNIQUE,
        payload_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        sent_at TEXT,
        attempts INTEGER NOT NULL DEFAULT 0,
        last_error TEXT)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS hive_outbox_state (
        aggregate_type TEXT NOT NULL,
        aggregate_id TEXT NOT NULL,
        last_sequence INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(aggregate_type,aggregate_id))""")
    cur.execute("""CREATE TABLE IF NOT EXISTS hive_events_archive (
        event_id TEXT PRIMARY KEY,
        origin_node TEXT,
        aggregate_type TEXT,
        aggregate_id TEXT,
        sequence INTEGER,
        idempotency_key TEXT,
        protocol TEXT,
        payload_json TEXT,
        created_at TEXT,
        applied_at TEXT)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS hive_dead_letters (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_id TEXT NOT NULL UNIQUE,
        payload_json TEXT NOT NULL,
        error TEXT,
        created_at TEXT NOT NULL)""")
    cur.execute("""CREATE TABLE IF NOT EXISTS hive_events (
        event_id TEXT PRIMARY KEY,
        origin_node TEXT NOT NULL DEFAULT '',
        aggregate_type TEXT NOT NULL,
        aggregate_id TEXT NOT NULL DEFAULT '',
        sequence INTEGER NOT NULL DEFAULT 0,
        idempotency_key TEXT NOT NULL UNIQUE,
        protocol TEXT NOT NULL DEFAULT 'sases-credit-v1',
        payload_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL,
        applied_at TEXT)""")


def record_event(event: dict) -> dict:
    event_id = str(event.get("event_id") or "").strip()
    key = str(event.get("idempotency_key") or event_id).strip()
    aggregate_type = str(event.get("aggregate_type") or "").strip()
    if not event_id or not key or not aggregate_type:
        return {"ok": False, "error": "missing event_id/idempotency_key/aggregate_type"}
    now = datetime.now().isoformat()
    with db_cursor(commit=True) as cur:
        _ensure(cur)
        cur.execute("SELECT event_id FROM hive_events WHERE idempotency_key=? OR event_id=?", (key, event_id))
        row = cur.fetchone()
        if row:
            return {"ok": True, "duplicate": True, "event_id": row["event_id"]}
        cur.execute("""INSERT INTO hive_events(event_id,origin_node,aggregate_type,aggregate_id,
            sequence,idempotency_key,protocol,payload_json,created_at) VALUES(?,?,?,?,?,?,?,?,?)""",
                    (event_id, str(event.get("origin_node") or ""), aggregate_type,
                     str(event.get("aggregate_id") or ""), int(event.get("sequence") or 0),
                     key, str(event.get("protocol") or "sases-credit-v1"),
                     json.dumps(event.get("payload") or {}, ensure_ascii=False), now))
    return {"ok": True, "duplicate": False, "event_id": event_id}


def list_events(limit: int = 100, aggregate_type: str = "", aggregate_id: str = "") -> list[dict]:
    with db_cursor() as cur:
        _ensure(cur)
        sql = "SELECT * FROM hive_events"
        params = []
        where = []
        if aggregate_type:
            where.append("aggregate_type=?")
            params.append(str(aggregate_type))
        if aggregate_id:
            where.append("aggregate_id=?")
            params.append(str(aggregate_id))
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY rowid DESC LIMIT ?"
        params.append(min(max(1, int(limit)), 500))
        cur.execute(sql, tuple(params))
        return [dict(r) for r in cur.fetchall()]


def get_event(event_id: str) -> dict | None:
    with db_cursor() as cur:
        _ensure(cur)
        cur.execute("SELECT * FROM hive_events WHERE event_id=?", (str(event_id),))
        row = cur.fetchone()
        return dict(row) if row else None


def enqueue_cur(cur, event: dict) -> dict:
    """Enqueue using an existing transaction cursor."""
    event_id = str(event.get("event_id") or "").strip()
    key = str(event.get("idempotency_key") or event_id).strip()
    if not event_id or not key:
        return {"ok": False, "error": "missing event_id/idempotency_key"}
    now = datetime.now().isoformat()
    _ensure(cur)
    cur.execute("SELECT id FROM hive_outbox WHERE event_id=? OR idempotency_key=?", (event_id, key))
    row = cur.fetchone()
    if row:
        return {"ok": True, "duplicate": True, "outbox_id": row["id"]}
    cur.execute("""INSERT INTO hive_outbox(event_id,idempotency_key,payload_json,created_at)
                   VALUES(?,?,?,?)""", (event_id, key, json.dumps(event, ensure_ascii=False), now))
    return {"ok": True, "duplicate": False, "outbox_id": cur.lastrowid}


def enqueue(event: dict) -> dict:
    """Put an event in the outbox, idempotently, for a future dispatcher."""
    with db_cursor(commit=True) as cur:
        return enqueue_cur(cur, event)


def pending(limit: int = 50) -> list[dict]:
    with db_cursor() as cur:
        _ensure(cur)
        cur.execute("SELECT * FROM hive_outbox WHERE sent_at IS NULL ORDER BY id ASC LIMIT ?", (int(limit),))
        return [dict(r) for r in cur.fetchall()]


def mark_sent(outbox_id: int, error: str = "") -> None:
    with db_cursor(commit=True) as cur:
        _ensure(cur)
        if error:
            cur.execute("UPDATE hive_outbox SET attempts=attempts+1,last_error=? WHERE id=?", (error[:500], int(outbox_id)))
        else:
            cur.execute("UPDATE hive_outbox SET sent_at=?,attempts=attempts+1,last_error=NULL WHERE id=?",
                        (datetime.now().isoformat(), int(outbox_id)))


def _post_event(peer: str, payload: dict) -> bool:
    import urllib.request
    req = urllib.request.Request(peer.rstrip("/") + "/hive/sync/event",
                                 data=json.dumps(payload, ensure_ascii=False).encode(),
                                 method="POST",
                                 headers={"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=8) as resp:
        return 200 <= resp.status < 300


def dispatch_once(peers=None, poster=None, limit: int = 200) -> dict:
    """Send pending outbox events to peers; retry with attempts, then dead-letter."""
    if peers is None:
        from .. import config
        peers = list(config.HIVE_PEERS or [])
    poster = poster or _post_event
    sent = 0
    errors = 0
    with db_cursor() as cur:
        _ensure(cur)
        cur.execute("SELECT * FROM hive_outbox WHERE sent_at IS NULL ORDER BY id ASC LIMIT ?", (int(limit),))
        rows = cur.fetchall()
    for row in rows:
        payload = json.loads(row["payload_json"] or "{}")
        agg_type = str(payload.get("aggregate_type") or "")
        agg_id = str(payload.get("aggregate_id") or "")
        seq = int(payload.get("sequence") or 0)
        if seq and agg_type and agg_id:
            with db_cursor() as cur:
                _ensure(cur)
                cur.execute("SELECT last_sequence FROM hive_outbox_state WHERE aggregate_type=? AND aggregate_id=?", (agg_type, agg_id))
                state = cur.fetchone()
            last_seq = int(state["last_sequence"] or 0) if state else 0
            if seq <= last_seq:
                mark_sent(int(row["id"]))
                sent += 1
                continue
            if seq > last_seq + 1:
                # Wait for the earlier event in this aggregate.
                continue
        ok = True
        err = ""
        for peer in peers:
            try:
                if not poster(peer, payload):
                    ok = False
                    err = "peer returned failure"
                    break
            except Exception as exc:
                ok = False
                err = f"{type(exc).__name__}: {exc}"
                break
        if ok:
            if seq and agg_type and agg_id:
                with db_cursor(commit=True) as cur:
                    _ensure(cur)
                    cur.execute("""INSERT INTO hive_outbox_state(aggregate_type,aggregate_id,last_sequence)
                                   VALUES(?,?,?) ON CONFLICT(aggregate_type,aggregate_id)
                                   DO UPDATE SET last_sequence=excluded.last_sequence""",
                                (agg_type, agg_id, seq))
            mark_sent(int(row["id"]))
            sent += 1
        else:
            errors += 1
            attempts = int(row["attempts"] or 0) + 1
            if attempts >= 5:
                with db_cursor(commit=True) as cur:
                    _ensure(cur)
                    cur.execute("INSERT OR IGNORE INTO hive_dead_letters(event_id,payload_json,error,created_at) VALUES(?,?,?,?)",
                                (row["event_id"], row["payload_json"], err[:500], datetime.now().isoformat()))
                    cur.execute("UPDATE hive_outbox SET attempts=?,sent_at=?,last_error=? WHERE id=?",
                                (attempts, datetime.now().isoformat(), err[:500], int(row["id"])))
            else:
                mark_sent(int(row["id"]), err)
    return {"sent": sent, "errors": errors, "peers": len(peers)}


def replay_dead(event_id: str) -> bool:
    """Move a dead-lettered event back to the outbox for another dispatch cycle."""
    with db_cursor() as cur:
        _ensure(cur)
        cur.execute("SELECT payload_json FROM hive_dead_letters WHERE event_id=?", (str(event_id),))
        row = cur.fetchone()
        if not row:
            return False
    with db_cursor(commit=True) as cur:
        _ensure(cur)
        cur.execute("DELETE FROM hive_dead_letters WHERE event_id=?", (str(event_id),))
        cur.execute("UPDATE hive_outbox SET sent_at=NULL,attempts=0,last_error=NULL WHERE event_id=?", (str(event_id),))
    return True


def dead_letters(limit: int = 100) -> list[dict]:
    with db_cursor() as cur:
        _ensure(cur)
        cur.execute("SELECT * FROM hive_dead_letters ORDER BY id DESC LIMIT ?", (int(limit),))
        return [dict(r) for r in cur.fetchall()]


def stats() -> dict:
    with db_cursor() as cur:
        _ensure(cur)
        cur.execute("SELECT COUNT(*) AS c FROM hive_events")
        events = int(cur.fetchone()["c"] or 0)
        cur.execute("SELECT COUNT(*) AS c FROM hive_outbox WHERE sent_at IS NULL")
        pending_count = int(cur.fetchone()["c"] or 0)
        cur.execute("SELECT COUNT(*) AS c FROM hive_dead_letters")
        dead = int(cur.fetchone()["c"] or 0)
        cur.execute("SELECT COUNT(*) AS c FROM hive_events_archive")
        archived = int(cur.fetchone()["c"] or 0)
        cur.execute("SELECT MAX(created_at) AS t FROM hive_events")
        last = cur.fetchone()["t"]
    return {"events": events, "pending": pending_count, "dead_letters": dead, "archived": archived, "last_event_at": last}


def record_sync(aggregate_type: str, body: dict, event_id: str = "") -> dict:
    """Record a legacy sync payload as a generic event with a stable key."""
    key = (str(body.get("idempotency_key") or body.get("msg_id") or body.get("event_id")
               or hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:32]))
    eid = event_id or (str(aggregate_type) + ":" + key)
    return record_event({"event_id": eid, "idempotency_key": eid, "origin_node": str(body.get("origin_node") or ""),
                         "aggregate_type": aggregate_type, "aggregate_id": key, "sequence": int(body.get("sequence") or 0),
                         "payload": body})


def archive_events(days: int = 30, limit: int = 1000) -> dict:
    """Move old inbox events to an archive table; returns counts."""
    from datetime import timedelta
    cutoff = (datetime.now() - timedelta(days=max(1, int(days)))).isoformat()
    with db_cursor(commit=True) as cur:
        _ensure(cur)
        cur.execute("SELECT * FROM hive_events WHERE created_at < ? ORDER BY rowid LIMIT ?", (cutoff, int(limit)))
        rows = cur.fetchall()
        for row in rows:
            cur.execute("""INSERT OR IGNORE INTO hive_events_archive(event_id,origin_node,aggregate_type,aggregate_id,
                sequence,idempotency_key,protocol,payload_json,created_at,applied_at) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                        (row["event_id"], row["origin_node"], row["aggregate_type"], row["aggregate_id"],
                         row["sequence"], row["idempotency_key"], row["protocol"], row["payload_json"],
                         row["created_at"], row["applied_at"]))
            cur.execute("DELETE FROM hive_events WHERE event_id=?", (row["event_id"],))
    return {"archived": len(rows), "cutoff": cutoff}
