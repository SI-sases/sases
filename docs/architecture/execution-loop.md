# 执行闭环：主 AGI 优化子 AGI，服务端优化 SASES

- Status: Accepted
- Owner: SASES ecosystem
- Related: `docs/architecture/adr-001-orchestrator-slot.md`

## Roles

```text
人类开发者
  目标 / 预算 / 最终审批 / stable 发布 / 数据与安全

SASES 生态管理员（我）
  优化 SASES：代码、工具、seed、上下文、构建、发布
  不替代主 AGI 执行用户任务

主 AGI（Orchestrator Slot）
  优化、修复、调配子 AGI
  可以执行，但不是默认执行者

子 AGI
  执行具体任务
  返回 TaskResult
  失败必须反馈主 AGI
```

## Loop

```text
用户
  -> 主 AGI：读历史、拆任务、选子 AGI
  -> 子 AGI 执行
      -> 成功：主 AGI 汇总给用户
      -> 失败：主 AGI 先优化子 AGI
          -> 补上下文 / 换工具 / 换子 AGI / 拆任务
          -> 预算内重试
              -> 成功：汇总
              -> 仍失败：
                  -> 用户收到结构化摘要
                  -> incident 回流服务端
                      -> 复现 / 修复 / 测试 / 构建 / 热更新
```

## TaskResult

```json
{
  "task_id": "",
  "parent_task_id": "",
  "agent_id": "",
  "status": "failed",
  "error_code": "E_NOT_FOUND",
  "retryable": false,
  "attempts": 1,
  "evidence": "",
  "context_needed": [],
  "suggested_action": ""
}
```

## Main AGI triage

```text
E_CONTEXT    -> 补上下文
E_TOOL       -> 换工具/参数
E_PERMISSION -> 请求确认
E_TIMEOUT    -> 增预算/拆任务
E_NOT_FOUND  -> 先定位，不重复同路径
E_MODEL      -> 换 agent profile
E_UNKNOWN    -> 重试一次，再 incident
```

规则：

- 子 AGI 自处理 1 次；
- 主 AGI 优化重派最多 2 次；
- 同类失败不重复；
- 超过预算进入 incident，不继续循环；
- 原始日志不直接给用户。

## Incident

```json
{
  "incident_id": "",
  "client_version": "",
  "agent_profile_version": 0,
  "orchestrator_agent_id": "",
  "child_agent_id": "",
  "error_code": "",
  "attempts": 2,
  "task_type": "",
  "sanitized_evidence": "",
  "reproduction": ""
}
```

必须脱敏：token、密码、私钥、用户文件内容。

## Server optimization

```text
incident inbox
  -> 聚类/去重
  -> 复现
  -> 定位代码/工具/seed/上下文
  -> 修复
  -> pytest/E2E/MCP contract
  -> build finalXX
  -> manifest/sha256
  -> canary
  -> stable
  -> 客户端热更新
```

## Acceptance

```text
[ ] 任意 agent 可成为主 AGI
[ ] 主 AGI 先读执行历史
[ ] 子 AGI 失败有 TaskResult
[ ] 主 AGI 先优化子 AGI
[ ] 同类失败不重复
[ ] 超过预算进入 incident
[ ] incident 可回流
[ ] 修复后可热更新
[ ] 客户端可回滚
```
