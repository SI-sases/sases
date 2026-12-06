# AGI Failure / Loop Event Protocol

This document defines the boundary between a sub AGI and the main AGI.

The sub AGI detects and reports. The main AGI diagnoses, records an incident, and escalates. It does not repair automatically.

## Sub AGI → Main AGI

### agent.failed

```json
{
  "type": "agent.failed",
  "agent_id": "agent_x",
  "node_id": "local",
  "goal": "publish",
  "failure_type": "selector",
  "error": "button not found",
  "trace_id": "trace_x",
  "step": 3
}
```

### agent.loop_suspected

```json
{
  "type": "agent.loop_suspected",
  "agent_id": "agent_x",
  "goal": "publish",
  "reason": "duplicate_action_suppressed",
  "action_key": "fs.read:{\"path\":\"README.md\"}",
  "step": 3,
  "trace_id": "trace_x"
}
```

The sub AGI may stop at a safe point, but must not choose a repair strategy.

## Main AGI → Incident

```json
{
  "agent_id": "agent_x",
  "failure_type": "loop",
  "error": "duplicate_action_suppressed",
  "trace_id": "trace_x",
  "status": "open",
  "attempts": 0,
  "repair_plan": {},
  "signal_json": "{"type":"action_repeat","streak":3}"
}
```

## Main AGI → Sub AGI repair (planned / approval-gated)

```json
{
  "action": "change_strategy",
  "reason": "duplicate_action_suppressed",
  "steps_before": 3,
  "steps_after": 1,
  "requires_approval": false
}
```

## Invariants

```text
1. Sub AGI reports, it does not decide repairs.
2. Main AGI owns diagnosis; repair is escalation-only until explicitly approved.
3. Loop is never auto-requeued unchanged.
4. Main AGI defaults to read-only supervision.
5. Every repair has a trace and a verification step.
6. A repair that cannot change strategy is escalated.
```

## Observability

```text
GET /incidents
GET /incidents?status=all
GET /incidents/{id}
GET /agents/{id}/trace
GET /agents/{id}/signals
GET /agents/{id}/timeline
GET /observability
GET /observability/loops
GET /observability/agents
```

`GET /agents/{id}/signals` returns observability-only loop signals:
`action_repeat`, `state_stall`, `no_progress`, `oscillation`.
It does not repair or execute.


## Trace observability fields

```text
GET /agents/{id}/trace
```

Each step may include:

```json
{
  "tool": "fs.read",
  "action_hash": "...",
  "state_hash": "...",
  "progress_hash": "...",
  "step": 2
}
```

These are observability fields only. They do not change execution decisions.


## Loop signal schema

```json
{
  "loop_suspected": true,
  "steps": 4,
  "signals": [
    {"type": "action_repeat", "streak": 3},
    {"type": "state_stall", "streak": 4},
    {"type": "no_progress", "streak": 10},
    {"type": "oscillation"}
  ]
}
```

Thresholds:

```text
action_repeat: 3
state_stall: 4
no_progress: 10
```


## Main AGI signal consumption

The supervisor reads active agent traces, computes loop signals, and creates a
`loop` incident when no incident already exists for that agent:

```text
/observability/loops
→ incident loop
→ signal_json
→ change_strategy
```
