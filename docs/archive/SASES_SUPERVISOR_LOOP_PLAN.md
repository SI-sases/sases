# SASES 主 AGI / 子 AGI 失败、异常与循环方案

## 1. 角色

```text
主 AGI
  监督
  诊断
  修复
  验证
  优化

子 AGI
  执行
  成功即结束
  失败/循环/卡住 → incident
```

主 AGI 默认只读：

```text
main_supervisor
```

执行只属于子 AGI。

## 2. 失败反馈

子 AGI 失败时：

```text
POST /agents/{id}/finish failed
POST /incidents
POST /escalations
```

incident 字段：

```text
agent_id
node_id
goal
failure_type
error
trace_id
status
attempts
repair_plan
```

## 3. failure_type

```text
transient
selector
login
captcha
quota
platform_limit
timeout
tool_bug
policy
data
loop
unknown
```

## 4. 循环检测

当前运行时已有：

```text
同一 browser.* 动作 + 同参数
最多 2 次
→ duplicate_action_suppressed
```

该错误现在：

```text
incidents.classify → loop
```

主 AGI 的修复计划：

```text
cancel
change_strategy
retry
```

禁止：

```text
loop → 直接 requeue
```

## 5. Supervisor

服务：

```text
sases-supervisor.service
```

循环：

```text
claim open incident
→ classify
→ diagnose
→ repair.apply
→ requeue / escalate
→ repair.verify
→ resolved / escalated
```

规则：

```text
transient / selector / timeout / quota / platform_limit
→ 自动 retry，最多 2 次

login / captcha / policy / data / loop
→ escalated

同一 incident 最多 2 次修复
```

## 6. 主 AGI 的工具

```text
inspect 只读
agent 监督
incident 处理
repair.plan / repair.verify
optimize
```

主 AGI 默认不能：

```text
browser.act
fs write
platform.post
```

## 7. 子 AGI 的工具

```text
browser.act
browser.snapshot
fs(action, scope)
document.read
platform 执行
```

写操作需要审批。

## 8. 后续

```text
P0
  loop_guard 状态指纹
  stalled watchdog
  禁止 loop requeue

P1
  change_target
  approval repair
  main-repair TTL
  repair.rollback

P2
  task / mcp / support 合并
  开发循环自检
  指标
```

## 9. 验收

```text
[ ] 子 AGI 失败创建 incident
[ ] loop 分类为 loop
[ ] loop 不自动 requeue
[ ] 主 AGI 只读
[ ] 修复最多 2 次
[ ] 修复后验证
[ ] 成功后 resolved
[ ] 失败后 escalated
```


## 10. 真实循环探测结果

已交给 SASES 真实执行：

```text
3 次完全相同的 fs.read README.md
```

修复前：

```text
status = done
未产生 incident
```

修复后：

```text
agent failed
error = loop_detected
count = 3
action_key = fs.read:{"path": "README.md"}
```

incident：

```text
failure_type = loop
status = escalated
repair_plan = cancel / change_strategy / retry
```

说明：

```text
主 AGI 已能在真实 local runtime 路径发现重复执行
并且不会对 loop 直接 requeue
```


## 11. 主 AGI 修复循环的真实结果

再一次交给 SASES：

```text
3 次完全相同的 fs.read README.md
```

执行过程：

```text
子 AGI -> loop_detected
主 AGI -> incident loop
主 AGI -> change_strategy
主 AGI -> 去重 steps
主 AGI -> 重新入队
子 AGI -> 执行 1 次
主 AGI -> verify
```

结果：

```text
incident status = resolved
attempts = 1
agent status = done
```

说明：

```text
主 AGI 已能发现循环、改变策略、修复子 AGI 并验证。
```


## 12. 高风险管理修复

新增 `repair_grants`：

```text
incident_id
action
expires_at
used_at
```

规则：

```text
TTL 10 分钟
单次使用
审批后发放
用后失效
```

高风险修复：

```text
rollback
deploy
delete
publish
```

必须：

```text
repair request
→ approval
→ grant
→ consume
→ apply
→ verify
```
