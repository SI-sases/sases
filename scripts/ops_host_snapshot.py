"""Read-only host service/timer/resource snapshot for the ops inspection loop."""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

HOSTS = {
    "hz": "10.0.0.1",
    "peer": "10.0.0.2",
    "sz": "10.0.0.3",
}
UNITS = (
    "sases-hive-dispatch", "sases-hive-compare", "sases-hive-archive",
    "sases-hive-health", "sases-credit-reconcile", "sases-cross-transfer-expire",
    "sases-hive-fence",
)


def _ssh(host, command, timeout=15):
    return subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=4", "-o", "StrictHostKeyChecking=no",
         "root@" + host, command],
        capture_output=True, text=True, timeout=timeout,
    )


def _remote_command():
    units = "; ".join(
        "printf '%s ' %s; systemctl show %s -p Result -p ExecMainStatus --value | tr '\n' ' '; echo"
        % (u, u, u) for u in UNITS
    )
    return (
        "echo SERVICE:; systemctl is-active sases || true; "
        "echo TIMERS:; %s; "
        "echo DISK:; df -P / | tail -1; "
        "echo MEM:; free -m | awk 'NR==2{print $7}'; "
        "echo DB:; p=$(pgrep -f 'uvicorn app_full:app' | head -1); [ -n \"$p\" ] && ls -l /proc/$p/cwd/users.db 2>/dev/null || ls -lt /root/sases*/users.db 2>/dev/null | head -1; "
        "echo BACKUP:; ls -lt /root/sases*/backups/users_*.db 2>/dev/null | head -1"
    ) % units


def _parse(host, text):
    out = {"host": host}
    section = None
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.endswith(":") and line[:-1] in ("SERVICE", "TIMERS", "DISK", "MEM", "DB", "BACKUP"):
            section = line[:-1]
            continue
        if section == "SERVICE":
            out["service"] = line
        elif section == "TIMERS":
            parts = line.split()
            if len(parts) >= 3:
                out.setdefault("timers", []).append({"unit": parts[0], "result": parts[1], "exit": parts[2]})
        elif section == "DISK":
            parts = line.split()
            if len(parts) >= 5:
                out["disk_use"] = parts[4]
                out["disk_free"] = parts[3]
        elif section == "MEM":
            try: out["mem_available_mb"] = int(line.split()[0])
            except Exception: pass
        elif section == "DB":
            out["db"] = line
        elif section == "BACKUP":
            out["backup"] = line
    return out


def _findings(snapshot):
    findings = []
    for name, item in snapshot.items():
        if item.get("error"):
            findings.append({"severity": "P1", "node": name, "category": "host_access",
                             "message": item["error"][:300], "fingerprint": f"host:{name}:access"})
            continue
        if item.get("service") != "active":
            findings.append({"severity": "P0", "node": name, "category": "service",
                             "message": "sases service=" + str(item.get("service")),
                             "fingerprint": f"host:{name}:service"})
        for t in item.get("timers") or []:
            if t.get("result") != "success" or str(t.get("exit")) != "0":
                findings.append({"severity": "P1", "node": name, "category": "timer",
                                 "message": "%s result=%s exit=%s" % (t.get("unit"), t.get("result"), t.get("exit")),
                                 "fingerprint": f"host:{name}:timer:{t.get('unit')}"})
        use = str(item.get("disk_use") or "").rstrip("%")
        try: use_pct = int(use)
        except Exception: use_pct = 0
        if use_pct >= 95:
            findings.append({"severity": "P0", "node": name, "category": "disk", "message": f"disk {use_pct}%",
                             "fingerprint": f"host:{name}:disk"})
        elif use_pct >= 90:
            findings.append({"severity": "P1", "node": name, "category": "disk", "message": f"disk {use_pct}%",
                             "fingerprint": f"host:{name}:disk"})
        if item.get("mem_available_mb") is not None and item["mem_available_mb"] < 200:
            findings.append({"severity": "P1", "node": name, "category": "memory",
                             "message": f"available={item['mem_available_mb']}MB",
                             "fingerprint": f"host:{name}:memory"})
        if not item.get("backup"):
            findings.append({"severity": "P1", "node": name, "category": "backup",
                             "message": "no recent users backup", "fingerprint": f"host:{name}:backup"})
    return findings


def run_and_record():
    snapshot = {}
    for name, host in HOSTS.items():
        try:
            r = _ssh(host, _remote_command())
            if r.returncode != 0:
                snapshot[name] = {"error": (r.stderr or r.stdout or "ssh failed")[:300]}
            else:
                snapshot[name] = _parse(name, r.stdout)
        except Exception as exc:
            snapshot[name] = {"error": "%s: %s" % (type(exc).__name__, exc)[:300]}
    findings = _findings(snapshot)
    try:
        from core.db import init_db
        from core.services import ops_inspection_service
        init_db()
        ops_inspection_service.record_inspection(findings, raw=snapshot, scope="host_snapshot")
    except Exception as exc:
        print("[host-snapshot] record failed: " + str(exc), file=sys.stderr)
    return snapshot, findings


if __name__ == "__main__":
    snap, findings = run_and_record()
    print(json.dumps({"snapshot": snap, "findings": findings}, ensure_ascii=False, indent=2))
