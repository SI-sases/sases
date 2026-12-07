# Database schema diff (2026-12-08)

Read-only snapshot. No tables were created or dropped.

## Counts

```text
杭州  170
香港  160
深圳  158
本机  163
```

`schema_version` is 24 on all nodes. The version alone does not describe
feature tables.

## Critical tables

```text
feedback_inbox
subagent_reports
```

All four nodes have both.

## Missing by node

### 杭州

```text
cross_transfer_inbox
```

杭州 has the other device/telemetry/push tables.

### 香港

```text
client_agent_events
control_commands
device_command_events
device_commands
device_grants
device_transfer_messages
interaction_steering
push_subscriptions
telemetry_events
user_blocks
user_devices
```

### 深圳

```text
client_agent_events
control_commands
device_command_events
device_commands
device_grants
device_transfer_messages
interaction_steering
push_subscriptions
source_credit_ledger
source_credit_state
telemetry_events
user_blocks
user_devices
```

### 本机

```text
client_agent_events
control_commands
cross_transfer_inbox
device_grants
hive_alerts
telemetry_events
user_blocks
voice_sessions
```

## Classification

Core data and feedback are consistent enough for the current user flow.

The differences are optional feature tables:

```text
device / control / telemetry / push
interaction steering
source credit
voice sessions
hive alerts
cross-transfer inbox
```

These tables are created by their services on demand. A missing table does not
always mean the service is broken; it means the feature has not been used on
that node.

## Do not

```text
Do not run CREATE TABLE for every missing table.
Do not copy one node's users.db onto another.
Do not reset schema_version.
```

## Recommended migration order

```text
1. Define a schema manifest (table -> owner service -> required/optional)
2. Mark feedback/subagent/approval/chat as required
3. Mark device/telemetry/push/etc as optional
4. On startup, ensure required tables only
5. Optional tables are created when their feature is enabled
6. Add a read-only schema audit endpoint/report
7. Compare again and accept known differences
```

## Acceptance

```text
[ ] required tables present on all nodes
[ ] optional differences documented
[ ] no destructive schema operation
[ ] schema audit available
```
