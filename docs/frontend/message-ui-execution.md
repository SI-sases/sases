# 消息 UI 执行入口约束

- Status: Accepted
- Scope: message page only
- Related: `docs/architecture/adr-001-orchestrator-slot.md`

## Hard constraints

```text
1. 不重构前端框架
2. 不改消息页整体布局
3. 执行相关内容只放在三条杠菜单
4. 用户需求只放在聊天输入胶囊
5. 相似功能必须合并、同步
6. 不新增独立页面入口
7. 不动其他页面、顶部、侧栏、设置页
8. 默认自动，能不让用户动手就不让用户动手
9. 能不让用户思考就不让用户思考
```

## Existing entry points

```text
三条杠：Harness 工具 / 性格 / 能力 / 设备配对 / 失败事件
胶囊：自由模式 / 能力 / 后台 / 子智能体 / 权限 / 性格
```

## Target menu

```text
执行中心        <- 新增；吸收“失败事件”
设备配对        <- 保留
Harness 工具    <- 不动
性格            <- 不动
能力            <- 不动
```

“失败事件”不再作为独立菜单项。

## Execution center

打开方式：

```text
三条杠 -> 执行中心
```

必须是消息页内抽屉，不跳页、不新路由。

内容：

```text
当前主 AGI
最近执行
失败事件
重试预算
工作区/仓库（后续）
```

## Capsules

不新增一排按钮。优先复用：

```text
🤖 主 AGI：当前选中的 agent
自由模式 -> 执行：自动
子智能体 0 -> 子任务 N · 失败 M
后台 -> 打开执行中心
```

如果必须新增，只允许：

```text
执行状态胶囊
```

展开：

```text
自动
需要确认
暂停
查看执行中心
```

失败不新增胶囊，只在“子智能体”或“后台”上加角标。

## Default behaviour

```text
用户发需求
-> 主 AGI 自动拆任务
-> 自动派子 AGI
-> 失败自动 triage
-> 预算内自动重试
-> 仍失败才提示
```

用户不需要：

```text
手动选子 AGI
手动重试
手动读日志
手动点“继续”
```

## Failure display

只显示：

```text
error_code
已尝试策略
需要确认什么
```

不显示：

```text
堆栈
原始日志
token
用户文件内容
```

## Forbidden

```text
新增独立执行页面
在顶部新增入口
在侧栏新增入口
改消息列表/输入框布局
把失败事件单独做成菜单项
把执行中心做成新路由
```

## Acceptance

```text
[ ] diff 只涉及三条杠菜单、胶囊、抽屉
[ ] 失败事件合并进执行中心
[ ] 执行中心是消息页抽屉
[ ] 胶囊复用现有项，最多新增执行状态
[ ] 默认自动
[ ] 其他页面无新增入口
[ ] 现有消息布局不变
```

## Current note

`static/incidents.html` 已存在，只能作为内部兜底，不再从菜单单独打开。
执行中心抽屉应直接消费 `/agent-runtime/incidents`。
