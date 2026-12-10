# ADR-001: 主 AGI 是 Orchestrator Slot，不是固定身份

- Status: Accepted
- Owner: SASES ecosystem
- Scope: client chat, agent runtime, incident loop
- Related: `docs/architecture/execution-loop.md`, `docs/frontend/message-ui-execution.md`

## Context

客户端聊天窗口直接面对用户。用户可以随时切换自己配置的智能体。
如果把“主 AGI”固定为 `__main_agi__`，会出现：

- 用户切换后，实际决策者与界面显示不一致；
- 不同智能体的 prompt/tool/policy 被混用；
- 子 AGI 失败后无人负责优化；
- 所有失败都直接抛给用户或开发者。

## Decision

“主 AGI”是一个**会话编排槽位**（Orchestrator Slot），不是固定 agent。

```text
conversation
  -> selected_agent_id
  -> agent_profile_version
  -> orchestrator slot
```

当前选中的 agent 占据槽位，负责：

- 理解用户目标；
- 读取执行历史与上下文；
- 拆解任务；
- 选择、派发、监督子 AGI；
- 子 AGI 失败时先优化子 AGI（上下文、工具、任务、agent）；
- 有界重试；
- 汇总结果；
- 仍失败时给用户结构化摘要，并生成 incident。

它不以“亲自执行”为首要目的，但保留执行能力。

## Role boundaries

```text
人类开发者
  目标、预算、最终审批、stable 发布、数据/安全决策

SASES 生态管理员（我）
  优化 SASES：代码、工具、seed、上下文、构建、发布
  不替代主 AGI 执行用户任务

主 AGI（Orchestrator）
  优化、修复、调配子 AGI
  可以执行，但不是默认执行者

子 AGI
  执行具体任务，返回 TaskResult；失败必须反馈主 AGI
```

## Failure loop

```text
子 AGI 失败
  -> 主 AGI 分类
  -> 补上下文 / 换工具 / 换子 AGI / 拆任务
  -> 重试（预算内）
  -> 成功：汇总用户
  -> 仍失败：用户结构化摘要 + incident
  -> 服务端优化者修复 SASES
  -> 测试 / 构建 / 热更新
```

预算：

```text
子 AGI 自处理 1 次
主 AGI 优化重派最多 1-2 次
超过预算：不再重复同策略，进入 incident
```

## Data

```text
orchestrator_sessions
  conversation_id, selected_agent_id, agent_profile_version, started_at

agent_profiles
  agent_id, version, model, prompt_ref, tools, policy, max_children, retry_budget

task_results
  task_id, parent_task_id, agent_id, status, error_code, retryable,
  attempts, evidence, context_needed, suggested_action

agent_incidents
  parent_run_id, child_run_id, error_code, evidence, created_at
```

## Non-goals

- 不把主 AGI 固定为 `__main_agi__`。
- 不做一个全局 “公用主 AGI” 进程处理所有客户。
- 不允许主 AGI 任意改代码、绕过审批、无限重试。
- 不把原始堆栈直接展示给用户。

## Consequences

- 需要记录每次会话选中的 agent 和 profile 版本。
- 子 AGI 结果必须结构化。
- 主 AGI 必须先优化子 AGI，而不是直接升级。
- 前端只显示当前主 AGI、执行状态和失败计数。

## Acceptance

- 任意具备编排能力的 agent 可以成为主 AGI。
- 切换 agent 后，模型/prompt/tool/policy 随之切换。
- 主 AGI 读取执行历史后再派发。
- 子 AGI 失败有 `error_code`。
- 同类失败不会无限重试。
- 第二次失败后产生 incident，并可回流服务端。
- 用户只看到结构化摘要。
