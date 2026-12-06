# Changelog

## v1.0.0

- Docker self-hosting
- Registration, login, SQLite persistence
- SASES Link
- HQ campaign / approval / task queue
- X adapter
- SASES Control MCP/CLI
- Cloud browser image

## 2026-12-02

- Local runtime documented (`docs/local-runtime.md`).
- Scheduled tasks: `sases_web` page target, strict DOM + database completion.
- One-time tasks disable after the first run.
- Consecutive identical failures pause the task with `repeated_failure`.
- One running row per task; concurrent runs return `already_running`.
- Task edit, history screenshots, queued/running status.
- SASES self restart (`POST /system/restart`).
- Memory schema v22: embeddings, backfill, FTS + vector hybrid recall.
- Project knowledge source refresh and same-source reindex fix.
- Main AGI monitoring deployed: repeated errors open escalation/incident;
  healthy events resolve both.
- Subpage route registry with root and detail argument restore.

## Unreleased

- MCP client (stdio, disabled by default)
- MCP tools in the capability capsule and agent schema
- Skill registry for `SKILL.md`
- Session event log with optional backfill
- Plugin registry (metadata MVP)
- Opt-in tool plugin runtime
- Memory store (global and session)
- Memory injection into agent prompt
- Tool workflow runner
- Light/dark theme in the capability settings
- Read-only marketplace index
- Unified tool risk and approval policy
- 小红书 adapter
- 抖音 adapter
- TikTok adapter
- Blogger adapter
- Hosted plan and usage metering
