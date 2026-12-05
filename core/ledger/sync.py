"""Hive ledger sync: full snapshot tables + append-only credit events."""
import asyncio
from datetime import datetime

from core.hive.config import DEGRADE_THRESHOLD, HIVE_ROLE, HIVE_MASTERS, NODE_ID, SYNC_INTERVAL
from core.node.client import hive_headers
from core.ledger.ledger import LEDGER_TABLES

_health = {"last_sync_at": None, "last_sync_ok": None, "consecutive_failures": 0, "degraded": False}


def get_sync_health():
    return dict(_health)


def _mark_sync_ok():
    _health["last_sync_at"] = datetime.utcnow().isoformat()
    _health["last_sync_ok"] = True
    _health["consecutive_failures"] = 0
    _health["degraded"] = False


def _mark_sync_fail(reason=""):
    _health["last_sync_at"] = datetime.utcnow().isoformat()
    _health["last_sync_ok"] = False
    _health["consecutive_failures"] += 1
    if _health["consecutive_failures"] >= DEGRADE_THRESHOLD:
        _health["degraded"] = True


def apply_credit_events(events):
    """Append credit_ledger events without deleting history."""
    from core.db import db_cursor
    if not events:
        return 0
    count = 0
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT hash FROM credit_ledger ORDER BY seq DESC, id DESC LIMIT 1")
        row = cur.fetchone()
        last_hash = (row["hash"] if row else "") or ""
        for e in events:
            cur.execute("SELECT 1 FROM credit_ledger WHERE transaction_id=? OR idempotency_key=?",
                        (e.get("transaction_id"), e.get("idempotency_key")))
            if cur.fetchone():
                continue
            if last_hash and str(e.get("prev_hash") or "") != last_hash:
                raise ValueError("ledger hash chain mismatch at seq " + str(e.get("seq")))
            cur.execute("INSERT OR IGNORE INTO credit_ledger(transaction_id,idempotency_key,business_type,"
                        "business_id,from_account,to_account,amount,asset_type,detail,created_at,seq,prev_hash,hash) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (e.get("transaction_id"), e.get("idempotency_key"), e.get("business_type"),
                         e.get("business_id", ""), e.get("from_account"), e.get("to_account"),
                         e.get("amount"), e.get("asset_type", "credits"), e.get("detail", ""),
                         e.get("created_at") or datetime.now().isoformat(), e.get("seq"), e.get("prev_hash"), e.get("hash")))
            cur.execute("SELECT changes()")
            if int(cur.fetchone()[0] or 0):
                count += 1
                last_hash = str(e.get("hash") or "")
    if count:
        from core.services import credit_ledger_service
        credit_ledger_service.rebuild_projections()
    return count


def _replace_table(cur, table, cols, rows):
    if table == "credit_ledger":
        return
    cur.execute(f"DELETE FROM {table}")
    placeholders = ",".join(["?"] * len(cols))
    col_list = ",".join(cols)
    for row in rows:
        cur.execute(f"INSERT INTO {table} ({col_list}) VALUES ({placeholders})", tuple(row))


async def _pull_credit_events(client, source):
    from core.services import credit_ledger_service as ledger
    cursor = ledger.get_sync_cursor(source)
    r = await client.get(f"{source}/hive/ledger/events", params={"after_seq": cursor, "limit": 500})
    if r.status_code != 200:
        raise RuntimeError("events HTTP " + str(r.status_code))
    data = r.json()
    applied = apply_credit_events(data.get("events") or [])
    next_seq = int(data.get("next_seq") or cursor)
    if next_seq > cursor:
        ledger.set_sync_cursor(source, next_seq)
    return applied


async def sync_from_master():
    if HIVE_ROLE != "slave" or not HIVE_MASTERS:
        return
    import httpx

    await asyncio.sleep(10)
    while True:
        try:
            ledger = {}
            source = ""
            async with httpx.AsyncClient(timeout=15, trust_env=False, headers=hive_headers()) as client:
                for m in HIVE_MASTERS:
                    try:
                        r = await client.get(f"{m}/hive/ledger")
                        data = r.json().get("ledger", {})
                        if data:
                            ledger = data
                            source = m
                            break
                    except Exception:
                        continue
                if not ledger:
                    _mark_sync_fail("empty ledger")
                else:
                    from core.db import db_cursor
                    with db_cursor(commit=True) as cur:
                        cur.execute("PRAGMA defer_foreign_keys=ON")
                        for table, cols in LEDGER_TABLES:
                            _replace_table(cur, table, cols, ledger.get(table, []))
                    applied = await _pull_credit_events(client, source)
                    print(f"[hive-sync] synced from {source}, credit_events={applied}")
                    _mark_sync_ok()
        except Exception as e:
            print(f"[hive-sync] failed: {e}")
            _mark_sync_fail("sync")
        await asyncio.sleep(SYNC_INTERVAL)


async def sync_from_authority(authority_url):
    import httpx

    await asyncio.sleep(15)
    while True:
        try:
            async with httpx.AsyncClient(timeout=15, trust_env=False, headers=hive_headers()) as client:
                r = await client.get(f"{authority_url}/hive/ledger")
                ledger = r.json().get("ledger", {})
                if ledger:
                    from core.db import db_cursor
                    with db_cursor(commit=True) as cur:
                        cur.execute("PRAGMA defer_foreign_keys=ON")
                        for table, cols in LEDGER_TABLES:
                            _replace_table(cur, table, cols, ledger.get(table, []))
                    applied = await _pull_credit_events(client, authority_url)
                    print(f"[hive-master-sync] credit_events={applied}")
                    _mark_sync_ok()
        except Exception as e:
            print(f"[hive-master-sync] error: {e}")
            _mark_sync_fail("authority")
        await asyncio.sleep(SYNC_INTERVAL)


async def periodic_sync_task():
    if HIVE_ROLE == "slave":
        await sync_from_master()
