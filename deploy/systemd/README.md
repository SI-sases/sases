# SASES systemd units

These units are for the private Hive deployment, not the public community edition.

| Unit | Host | Requires |
|---|---|---|
| `sases-standby-backup.*` | HZ | `/root/hz_standby_backup.py`, `/root/sases/venv` |
| `sases-peer-standby-pull.*` | peer | `/root/peer_pull_standby.py`, `/root/sases-unified/.env` |
| `sases-failover-check.*` | peer | `/root/hive_failover_watchdog.py`, `/root/sases/venv` |
| `sases-failover-recover.*` | peer | `/root/hive_failover_recover.py`, `/root/sases/venv` |

Install:

```bash
cp deploy/systemd/<unit> /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now <timer>
```

Secrets stay in root-only env files; do not commit them.
