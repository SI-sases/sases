# Architecture

## Current local runtime

```text
Browser (static SPA)
    │  HTTP / SSE
    ▼
FastAPI 127.0.0.1:8001
    │
    ├── message send / agent loop / tools
    ├── scheduled tasks
    ├── memory recall (FTS + optional embeddings)
    ├── project knowledge (SQLite FTS + embeddings)
    └── SQLite users.db
```

The local app owns the user's conversations, scheduled tasks, memory, project
knowledge, and execution history.

## Scheduled tasks

A scheduled task has a target:

```text
conversation    send the task into an existing conversation
sases_web       open the SASES page, send, execute, and verify
agent_goal      run the existing agent loop
http            call an HTTP endpoint
browser_page    drive a browser page
```

The canonical human-visible path is `sases_web`:

```text
scheduled_tasks
  → scheduler
  → sases_web target
  → SASES web page
  → user message + assistant reply
  → DOM + database verification
  → screenshot + scheduled_task_runs
```

One-time tasks disable themselves after the first run. Two identical failures
pause the task with `paused_reason=repeated_failure`. A run lock prevents two
concurrent executions of the same task.

## Main AGI

```text
Sub nodes / clients
    │  events + heartbeats
    ▼
Main AGI (agi/server.py, port 8099)
    ├── /health /nodes /events
    ├── /incidents /escalations
    ├── /feedback
    └── SQLite data/agi.db
```

Main AGI records repeated node errors, opens an escalation and incident, and
closes both when a healthy event arrives. It does not change production code or
restart services automatically.

## Legacy HQ / executor flow

The older campaign flow remains available:

```text
Agent or human
  → create campaign
  → approve
  → queued task
  → executor claims
  → adapter publishes
  → receipt returns to HQ
```

## Adapter contract

```python
class Adapter:
    platform = "example"

    def check_login(self, page) -> str: ...
    def publish(self, task: dict, page) -> dict: ...
```

Receipt:

```json
{
  "ok": true,
  "platform": "example",
  "url": "https://example.com/post/123",
  "screenshot": "data/screenshots/example-123.png",
  "published_at": "2026-11-26T00:00:00+08:00"
}
```

## Browser sessions

- **Local executor:** Edge/Chromium CDP with the operator's logged-in profile.
- **Cloud browser:** headless Chromium for public pages; no user session.

Do not expose CDP to the public network.

## Data

- `users.db`: users, conversations, messages, scheduled tasks/runs, memory,
  project knowledge.
- `data/agi.db`: main AGI events, nodes, incidents, escalations.
- Screenshots and task artifacts: `D:\SASES-Tasks` on Windows.
- Secrets: `.env` or the Settings UI, not Git.

## Network

Nodes use a private overlay network for task traffic. Public docs do not publish
node addresses. Keep management ports private.
