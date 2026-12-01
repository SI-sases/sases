# Local runtime (Windows)

This is the current single-node runtime used for local development and the
SASES web UI. It is separate from the Docker deployment in `quickstart.md`.

## Layout

```text
SASES root          C:\Users\xiaomai\sases
virtualenv          venv312\
database            users.db
static web UI       static/
task artifacts      D:\SASES-Tasks\
```

Do not put task artifacts on the system drive.

## Start

From the repository root:

```powershell
.\venv312\Scripts\python.exe -m uvicorn app_full:app `
  --host 0.0.0.0 --port 8001 --log-level warning --no-access-log
```

Open:

```text
http://127.0.0.1:8001/static/index.html
```

`scripts/run_forever.py` starts uvicorn and restarts it after a clean exit.
`POST /system/restart` writes `restart_signal.txt`, starts
`scripts/self_restart.py`, and lets the app come back on port 8001.

## Health

```powershell
Invoke-WebRequest http://127.0.0.1:8001/health
Invoke-WebRequest http://127.0.0.1:8001/version
```

Expected:

```json
{"ok": true, "db": "ok", "schema_version": 22}
```

## Scheduled tasks

The scheduler is part of the same app process.

Targets:

```text
conversation   send into an existing conversation
sases_web      open the web page, send, execute, verify
agent_goal     run the existing agent loop
http           call an HTTP endpoint
browser_page   drive a browser page
```

`sases_web` is the canonical visible path. A task run is `ok` only when the
page shows the user message and an assistant reply and the database confirms
the assistant message.

Artifacts:

```text
D:\SASES-Tasks\schedule_runs\<task_id>-sases-web.png
D:\SASES-Tasks\schedule_runs\<task_id>-<timestamp>.json
```

One-time tasks disable themselves. Two identical failures pause the task with
`paused_reason=repeated_failure`. Concurrent runs of one task return
`already_running`.

## Memory and project knowledge

- `safety_memory` has schema v22 embedding columns.
- `recall` uses FTS plus optional embeddings and falls back to FTS.
- Backfill:

```powershell
.\venv312\Scripts\python.exe scripts\backfill_memory_embeddings.py --limit 200
.\venv312\Scripts\python.exe scripts\backfill_memory_embeddings.py --limit 200 --apply
```

## Tests

```powershell
.\venv312\Scripts\python.exe -m pytest tests -q `
  --ignore=tests\ui --ignore=tests\legacy
```

Expected:

```text
313 passed
```

## Main AGI

The main AGI is a separate service on the private overlay:

```text
10.0.0.3:8099
```

It exposes `/health`, `/nodes`, `/events`, `/incidents`, `/escalations`, and
`/feedback`. It records repeated node errors and closes the incident after a
healthy event. It does not edit production code or restart services.

## Troubleshooting

| Symptom | Check |
|---|---|
| 8001 refuses connection | `Get-NetTCPConnection -LocalPort 8001`; check `data/manual_uvicorn*.err` |
| Page loads but JS fails | Ctrl+F5; check `?v=` asset version in `static/index.html` |
| Task stays running | `scheduled_task_runs`; check the screenshot and task JSON |
| Task paused | `paused_reason`; `repeated_failure` means two identical failures |
| Main AGI unreachable | check WireGuard route and `systemctl status sases-agi` on 10.0.0.3 |
