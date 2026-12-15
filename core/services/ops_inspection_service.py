"""Persistent operations inspection findings and incident tracking."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime

from core.db import db_cursor


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _fingerprint(finding: dict) -> str:
    given = str(finding.get("fingerprint") or "").strip()
    if given:
        return given
    raw = "|".join(str(finding.get(k) or "") for k in ("node", "category", "message"))
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:24]


def record_inspection(findings: list[dict], raw: dict | None = None, scope: str = "daily",
                      overall_status: str = "ok", run_id: int | None = None) -> dict:
    now = _now()
    findings = [dict(f or {}) for f in (findings or [])]
    p0 = sum(1 for f in findings if str(f.get("severity") or "").upper() == "P0")
    p1 = sum(1 for f in findings if str(f.get("severity") or "").upper() == "P1")
    with db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO ops_inspections(run_id, started_at, finished_at, scope, overall_status, "
            "p0_count, p1_count, raw_json, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (run_id, now, now, scope, overall_status, p0, p1,
             json.dumps(raw or {}, ensure_ascii=False) if raw is not None else None, now),
        )
        inspection_id = cur.lastrowid
        for f in findings:
            fp = _fingerprint(f)
            severity = str(f.get("severity") or "P1").upper()
            status = str(f.get("status") or "open").lower()
            cur.execute(
                "SELECT id, status FROM ops_findings WHERE fingerprint=?", (fp,),
            )
            row = cur.fetchone()
            if row:
                cur.execute(
                    "UPDATE ops_findings SET inspection_id=?, severity=?, node=?, category=?, "
                    "message=?, evidence=?, status=?, last_seen=?, owner=COALESCE(?, owner), "
                    "next_action=COALESCE(?, next_action) WHERE fingerprint=?",
                    (inspection_id, severity, f.get("node"), f.get("category"), f.get("message"),
                     f.get("evidence"), "open" if row["status"] == "resolved" else row["status"],
                     now, f.get("owner"), f.get("next_action"), fp),
                )
            else:
                cur.execute(
                    "INSERT INTO ops_findings(inspection_id, fingerprint, severity, node, category, "
                    "message, evidence, status, first_seen, last_seen, owner, next_action) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (inspection_id, fp, severity, f.get("node"), f.get("category"), f.get("message"),
                     f.get("evidence"), status, now, now, f.get("owner"), f.get("next_action")),
                )
    return {"inspection_id": inspection_id, "findings": len(findings), "p0": p0, "p1": p1}


def list_findings(status: str | None = None, severity: str | None = None,
                  node: str | None = None, limit: int = 100) -> list[dict]:
    sql = "SELECT * FROM ops_findings"
    args = []
    where = []
    if status:
        where.append("status=?"); args.append(str(status))
    if severity:
        where.append("severity=?"); args.append(str(severity).upper())
    if node:
        where.append("node=?"); args.append(str(node))
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY CASE severity WHEN 'P0' THEN 0 WHEN 'P1' THEN 1 ELSE 2 END, last_seen DESC LIMIT ?"
    args.append(max(1, min(int(limit), 500)))
    with db_cursor() as cur:
        return [dict(r) for r in cur.execute(sql, args).fetchall()]


def prompt_block(limit: int = 5) -> str:
    """Small open-findings block for the main agent context."""
    try:
        rows = list_findings(status="open", limit=max(limit, 1))
    except Exception:
        return ""
    rows = [r for r in rows if str(r.get("severity") or "").upper() in ("P0", "P1")][:limit]
    if not rows:
        return ""
    lines = ["【未关闭巡检问题】"]
    for r in rows:
        lines.append("- [%s] %s / %s: %s" % (
            str(r.get("severity") or "P1"), str(r.get("node") or "-"),
            str(r.get("category") or "-"), str(r.get("message") or "")[:240]))
    return "\n".join(lines)


def sync_admin_tasks(user_id: int, conversation_id: int, run_id: int | None = None) -> dict:
    """Merge open P0/P1 findings into an admin conversation's todo list."""
    with db_cursor() as cur:
        row = cur.execute("SELECT is_admin FROM users WHERE id=?", (int(user_id),)).fetchone()
    if not row or not int(row["is_admin"] or 0):
        return {"ok": True, "added": 0, "skipped": "not_admin"}
    try:
        from . import todo_service
        current = todo_service.get(conversation_id, run_id)
        if not current and run_id:
            current = todo_service.latest(conversation_id)
        current = [dict(t) for t in (current or []) if isinstance(t, dict)]
        existing = {str(t.get("content") or "") for t in current}
        added = 0
        for f in list_findings(status="open", limit=50):
            if str(f.get("severity") or "").upper() not in ("P0", "P1"):
                continue
            content = "[巡检] %s %s/%s: %s" % (
                f.get("severity"), f.get("node") or "-", f.get("category") or "-",
                str(f.get("message") or "")[:180])
            if content in existing:
                continue
            current.append({"content": content, "status": "pending"})
            existing.add(content)
            added += 1
            try:
                from . import task_graph_service
                task_graph_service.create_task(
                    conversation_id, run_id or 0, content, root_goal="巡检",
                    owner=f.get("owner"), fingerprint="ops:" + str(f.get("fingerprint") or content),
                )
            except Exception:
                pass
        if added:
            todo_service.write(user_id, conversation_id, run_id, current)
        return {"ok": True, "added": added}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def update_finding(fingerprint: str, status: str | None = None, owner: str | None = None,
                   next_action: str | None = None) -> bool:
    if status and status not in ("open", "acked", "resolved", "wontfix"):
        raise ValueError("invalid status")
    with db_cursor(commit=True) as cur:
        cur.execute(
            "UPDATE ops_findings SET status=COALESCE(?, status), owner=COALESCE(?, owner), "
            "next_action=COALESCE(?, next_action), resolved_at=CASE WHEN ?='resolved' THEN ? ELSE resolved_at END "
            "WHERE fingerprint=?",
            (status, owner, next_action, status, _now(), fingerprint),
        )
        return bool(cur.rowcount)


def findings_from_hive_audit(audit: dict) -> list[dict]:
    findings = []
    nodes = audit.get("nodes") or {}
    schemas = {}
    commits = {}
    health_versions = {}
    avatar_bad = []
    manifest_bad = []
    for name, node in nodes.items():
        health = node.get("/health") or {}
        version = node.get("/version") or {}
        if (health.get("avatar_moderation") or {}).get("ready") is False:
            avatar_bad.append(name)
        if (health.get("static_manifest") or {}).get("ok") is False:
            manifest_bad.append(name)
        if health.get("error") or health.get("ok") is False:
            findings.append({"severity": "P0", "node": name, "category": "node_health",
                             "message": str(health.get("error") or health.get("error") or "health not ok")[:300],
                             "fingerprint": f"health:{name}"})
        if health.get("schema_version") is not None:
            schemas.setdefault("schema", set()).add(str(health.get("schema_version")))
        if version.get("schema_version") is not None:
            schemas.setdefault("version_schema", set()).add(str(version.get("schema_version")))
        if version.get("commit"):
            commits[name] = str(version.get("commit"))
        if health.get("version"):
            health_versions[name] = str(health.get("version"))
    if len({v for values in schemas.values() for v in values}) > 1:
        findings.append({"severity": "P0", "node": "cluster", "category": "schema_mismatch",
                         "message": "schema_version mismatch", "fingerprint": "cluster:schema_mismatch"})
    if len(set(commits.values())) > 1:
        findings.append({"severity": "P1", "node": "cluster", "category": "commit_mismatch",
                         "message": "commit mismatch: " + str(commits), "fingerprint": "cluster:commit_mismatch"})
    if len(set(health_versions.values())) > 1:
        findings.append({"severity": "P1", "node": "cluster", "category": "health_version_mismatch",
                         "message": "health version labels: " + str(health_versions),
                         "fingerprint": "cluster:health_version_mismatch"})
    if avatar_bad:
        findings.append({"severity": "P1", "node": "cluster", "category": "avatar_moderation_unavailable",
                         "message": "avatar moderation not ready: " + str(avatar_bad),
                         "fingerprint": "cluster:avatar_moderation"})
    if manifest_bad:
        findings.append({"severity": "P1", "node": "cluster", "category": "static_manifest",
                         "message": "static manifest not ok: " + str(manifest_bad),
                         "fingerprint": "cluster:static_manifest"})
    for name, node in nodes.items():
        status = node.get("/hive/status") or {}
        if status.get("dead_letters"):
            findings.append({"severity": "P0", "node": name, "category": "hive_dead_letters",
                             "message": f"dead_letters={status['dead_letters']}",
                             "fingerprint": f"hive:{name}:dead_letters"})
        if status.get("pending"):
            findings.append({"severity": "P1", "node": name, "category": "hive_pending",
                             "message": f"pending={status['pending']}",
                             "fingerprint": f"hive:{name}:pending"})
        rec = node.get("/hive/reconcile") or {}
        for peer in rec.get("peers") or []:
            if not peer.get("ok") or peer.get("diff"):
                findings.append({"severity": "P0", "node": name, "category": "ledger_mismatch",
                                 "message": f"reconcile {peer.get('peer')} ok={peer.get('ok')}",
                                 "fingerprint": f"hive:{name}:reconcile:{peer.get('peer')}"})
        alerts = (node.get("/hive/alerts") or {}).get("alerts") or []
        if alerts:
            findings.append({"severity": "P1", "node": name, "category": "historical_alerts",
                             "message": f"unresolved alerts={len(alerts)}",
                             "fingerprint": f"hive:{name}:alerts"})
    return findings
