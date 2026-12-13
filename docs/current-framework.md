# SASES 当前框架 v0.1

状态：现状记录，不是目标架构
目的：后续改动前先知道谁负责什么。

## 1. 运行入口

```text
app_full.py
core/bootstrap.py
core/api_routes/*
core/services/*
```

```text
FastAPI + SQLite + 静态 SPA + PyQt 启动器
```

## 2. 节点数据

| 数据 | 表 | 主写 |
|---|---|---|
| 节点目录 | node_catalog | 官方启动补齐 |
| 节点资产 | node_assets | 节点写入主路径 |
| 发布投影 | node_manifests | 发布时投影 |
| 图 | node_graphs | 图服务 |
| 节点结果 | node_graph_results | 运行服务 |
| 场景投影 | scene_objects | 场景服务 |
| 视图配置 | scene_view_profiles | 视图服务 |

规则：

```text
node_assets 主读
node_catalog 官方目录
node_manifests 发布投影
rebuild 只补缺
```

## 3. 图与执行

```text
create/update/delete graph
validate_graph
apply_patch
run
quote
node-graph results
```

当前执行：

```text
同步
按节点类型分发
少量内置类型
无 Job
无适配器绑定
```

已有执行：

```text
si.task
si.tool
si.agent / si.subagent
si.media.*
si.3d.box
si.3d.export
```

## 4. 槽位

```text
PORT_TYPES
```

规则：

```text
输出可扇出
输入默认单连
类型不匹配拒绝
旧边 out/in 规范到第一个槽
```

未完成：

```text
多输入 reducer
Reroute
Primitive
组合节点
槽位 UI 完整化
```

## 5. 聊天

```text
正式聊天：chat_*.js + chat_* 服务
节点编辑器：内联聊天
```

问题：

```text
两套消息渲染
两套引用/附件逻辑
```

目标：

```text
ChatView / ChatTransport 共用
```

## 6. 能力

```text
GET /agent/capabilities
```

当前是操作能力列表：

```text
credits.*
nodes.*
graphs.*
agents.*
market.*
```

未完成：

```text
node capability
adapter capability
unbound 状态
```

## 7. 工具与插件

```text
tool_executor
tool_policy
plugin_registry
plugin_runtime
```

插件：

```text
plugins/ 目录
plugin.json
plugins 表
```

规则：

```text
文件插件
最小权限
不执行任意 shell
```

## 8. 产物

```text
agent_artifacts
attachments
asset_snapshots
uploads
```

现状：

```text
3D 产物只写 data/artifacts 路径
缺少 artifact 元数据登记
```

目标：

```text
统一 artifact_id / hash / owner / format
```

## 9. 积分/信任/市场

```text
credit_*
source_credit_*
node_trust
market_*
node_entitlements
```

这些已有，不另起账本。

## 10. 前端

```text
static/modules/discover.js
static/modules/chat*.js
static/node_editor.html
static/css/*
```

节点编辑器：

```text
FloatingPanels
小地图
STL 预览
引用
智能体胶囊
```

问题：

```text
内联脚本过大
聊天重复
槽位 UI 未完整
```

## 11. 当前债务

```text
P0 聊天双轨
P0 能力/节点契约未统一
P0 Job/Artifact 未统一
P1 组合节点未做
P1 槽位 UI 不完整
P1 3D 只是验证件
P2 工业/AR/VR 只有计划
```

## 12. 不改

```text
任务解救逻辑
现有积分账本
现有市场主流程
现有信任主流程
```

## 13. 下一步

```text
1. 合并能力
2. 聊天复用
3. Job/Artifact 契约
4. 图 v2
5. 契约测试
```

## 14. 验收

```text
[ ] 一张表一个主写
[ ] 一个能力入口
[ ] 一个聊天实现
[ ] 一个 Job
[ ] 一个产物入口
[ ] 旧图可读
[ ] 任务解救逻辑不变
```
