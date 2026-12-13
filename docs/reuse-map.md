# SASES 复用地图 v0.1

目的：先复用，再扩展；同类能力只保留一个所有者。

## 1. 总原则

```text
一个能力一个所有者
能扩展不新建
语义不同不硬接
先契约后 UI
旧数据只读迁移
```

## 2. 复用表

| 能力 | 现有所有者 | 处理 | 不新建 |
|---|---|---|---|
| 聊天 | `chat_service` / `chat_*` / `ChatView` | 扩展 | 第二套聊天 |
| 智能体 | `/models/list` / `call_agent_chat` | 复用 | 第二套智能体 |
| 能力 | `/agent/capabilities` | 扩展字段 | 第二套能力表 |
| 工具 | `tool_executor` / `tool_policy` | 复用 | 第二套执行器 |
| 审批 | `approvals` | 复用 | 第二套审批 |
| 积分 | `credit_*` | 复用 | 第二套账本 |
| 信任 | `node_trust_service` | 复用 | 第二套信任 |
| 市场 | `market_*` | 复用 | 第二套市场 |
| 插件 | `plugin_registry` / `plugin_runtime` | 复用 | 第二套插件 |
| 产物 | `agent_artifacts` / `attachments` | 复用 | 第二套文件体系 |
| 场景 | `scene_object_service` | 复用 | 第二套投影 |
| 浮窗 | `FloatingPanels` | 复用 | 第二套浮窗 |
| 配置 | feature flags / CDK | 复用 | 第二套开关 |

## 3. 当前重复与处理

| 重复项 | 现状 | 处理 |
|---|---|---|
| 节点编辑器内联聊天 | 与正式聊天两套 | 接 ChatView/ChatTransport |
| 能力注册表 | 曾新增 `capability_spec_service` | 已删除，统一到 `/agent/capabilities` |
| 3D 产物 | `data/artifacts` 仅路径 | 登记到 artifact/attachment |
| 插件注册表 | 曾有两套 | 已统一到 `plugin_registry` |
| 场景渲染 | 多套函数 | 统一入口已做，ItemRenderer 待做 |
| 长任务 | 无统一 Job | 先审计 `async_task_pool`，再决定 |

## 4. 能力分层

```text
agent capability   主 AGI 可调用的动作
node capability    图里的能力契约
adapter capability 外部实现
```

三层可以共用一个注册表，但字段必须区分：

```json
{
  "id": "xr.anchor",
  "kind": "node",
  "runtime": "unbound",
  "inputs": [],
  "outputs": []
}
```

## 5. 复用边界

必须复用：

```text
聊天
引用
附件
智能体
工具审批
积分
信任
市场
插件
产物
场景
```

不能强行复用：

```text
图执行不能塞进聊天循环
3D 引擎不能塞进 media_service
工业写入不能塞进 credit
组合节点不能塞进 scene_objects
```

## 6. 执行顺序

```text
1. 合并能力注册表
2. 聊天复用
3. 工具/审批复用
4. 产物复用
5. 插件/适配器复用
6. 节点编辑器只做投影
7. 一个垂直切片
```

## 7. 验收

```text
[ ] 一个聊天实现
[ ] 一个能力注册表
[ ] 一个工具入口
[ ] 一个产物入口
[ ] 一个插件注册表
[ ] 一个积分账本
[ ] 一个场景投影
[ ] 旧图可打开
```
