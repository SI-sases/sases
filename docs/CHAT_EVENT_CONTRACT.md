# Chat Event Contract

## 单一职责

```text
agent_messages  = 会话上下文权威日志
chat_events     = UI 投影 / 重放 / 审批状态
messages        = 旧 UI 兼容层，逐步只读
```

## 事件类型

```text
user
assistant_delta
final
tool_call
tool_result
approval_request
approval_result
turn_end
error
```

`assistant_final` 不是独立类型，统一写 `final`。

## 投影规则

| agent_messages | chat_events |
|---|---|
| role=user | user |
| assistant + tool_calls | tool_call（每个 call 一条） |
| role=tool | tool_result |
| assistant + text | final |
| approval | approval_request / approval_result |
| run end | turn_end |

## 幂等键

```text
source_key = agent_message_id + ":" + 事件序号
UNIQUE(conversation_id, source_key)
```

## 写入顺序

```text
1. 写 agent_messages
2. 投影 chat_events
3. UI 按 seq 渲染
```

## 禁止

```text
UI 直接读 messages 作为运行状态
chat_events 反向作为 agent 上下文
同一 turn 重复写 final
```

## 回滚

```env
SASES_CHAT_PROJECTOR=0
SASES_CONTEXT_BUILDER=0
```

关闭后仍使用旧 messages / history。
