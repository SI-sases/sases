# SASES 节点栈审计（Phase 0）

审计日期：2026-12-13
范围：节点目录、资源投影、图编辑、智维空间、聊天、市场、积分、插件、媒体、打包。

## 1. 结论

当前系统已经形成完整主链路，但存在四类结构性问题：

1. 数据双写：node_catalog / node_assets / node_manifests。
2. 前端多套渲染：智维空间、任务节点、用户节点、场景对象、聊天各有一套。
3. 浮窗与聊天存在旧实现残留。
4. 插件、媒体、包格式已有能力，但测试和交付闭环不足。

建议：不合并智维空间与节点编辑器的界面；合并数据与引擎，拆出共享渲染层。

## 2. 当前主链路

- 节点目录：node_catalog + node_assets，资产默认主读。
- 图：node_graphs / node_graph_results / node_graph_runs。
- 场景投影：scene_objects / scene_view_profiles。
- 聊天：node_chat_messages + 内联 ChatView。
- 市场：node_listings / node_market_orders / node_entitlements。
- 积分：credit_ledger / credit_stakes / credit_risk_events / source_credit_*。
- 插件：plugins 表 + plugins/ 目录 + plugin_registry_service。
- 媒体：media_service + imageio-ffmpeg + /uploads。
- 包：.sasesgraph / .sasespack，含 checksums、signature、plugins、assets。

## 3. 发现清单

### P0-1 数据双写

证据：

- `core/services/node_catalog_service.py` 同时 INSERT/UPDATE `node_catalog` 并 upsert `node_asset_store`。
- `core/services/node_workspace_service.py` 仍写 `node_manifests`。
- 启动时 `node_asset_service.rebuild_all()` 再从 catalog/manifests 反向重建 assets。

风险：

- 任意一侧写失败会出现不一致。
- 启动重建会覆盖 assets 中的新字段。
- 迁移和回滚困难。

决策：UNIFY。

目标：

```text
node_assets 唯一主写
node_catalog 只读投影
node_manifests 只读投影
```

### P0-2 智维空间多套渲染

证据：

- `renderMapNodes()` 画任务节点。
- `renderDemoNodes()` 画演示用户/设施/推荐节点。
- `renderSceneObjects()` 画 scene_objects。
- `resolveWisdomCollisions()` 与 `fitWisdomAll()` 独立修改位置和相机。

风险：

- 三套坐标体系、三套 LOD、三套点击行为。
- tab 切换曾因 `__wisdomTasks` 未赋值清空任务节点（已修复）。
- 新节点类型需要改三处。

决策：MERGE。

目标：

```text
SceneRenderer
  - 输入统一 scene items
  - 统一坐标、LOD、点击、碰撞
  - 任务/用户/设施/场景对象只是不同 item type
```

### P0-3 聊天两套实现

证据：

- 正式聊天：`static/modules/chat.js` / `chat_ui.js`。
- 节点编辑器：`static/node_editor.html` 内联 chatAdd、消息气泡、附件、OCR 入口。
- 两套 CSS 结构相似，但消息持久化、附件、引用各自实现。

风险：

- 修一处漏一处。
- 消息格式漂移。
- 节点编辑器聊天无法直接复用正式聊天的工具调用、思考折叠、流式能力。

决策：SPLIT + UNIFY。

拆分：

```text
ChatView（渲染/滚动/附件/引用）
ChatTransport（发送/重试/流式）
```

统一：

```text
节点编辑器作为 ChatView 的一个宿主
正式聊天作为另一个宿主
```

### P0-4 浮窗旧代码残留

证据：

- `node_editor.html` 仍有 `bindChatDrag`、`restoreChatRect`、`bindMore`、`restoreMore` 等旧实现。
- 新 `FloatingPanels` 已接管聊天和工具，但旧函数未删除。
- 媒体预览也已注册到 `FloatingPanels`。

风险：

- 重复绑定、重复 localStorage key、维护误判。
- 新插件面板会误用旧实现。

决策：REMOVE（在确认无引用后删除旧函数）。

### P1-1 插件注册表重复（已修）

发现：

- 旧 `plugin_registry.py` + `plugins/` + `plugins` 表。
- 新 `plugin_registry_service.py` 又建 `plugin_registry` 表。

已处理：

- `plugin_registry_service` 改为包装旧 registry。
- `sases.media` 落到 `plugins/sases.media/plugin.json`。
- 旧的重复表不再写入。

后续：

- 删除/迁移旧 `plugin_registry` 表。
- 插件节点类型从 manifest 动态进入 catalog 或 palette，不再硬编码到 OFFICIAL。

### P1-2 媒体路径解析重复

证据：

- `media_service._resolve()` 处理 `/uploads/`。
- `node_graph_routes.media_preview` 又单独处理 `/uploads/`。

决策：UNIFY。

目标：

```text
media_asset_service.resolve_path()
```

### P1-3 包职责过重

证据：

- `node_graph_routes.py` 同时承担 CRUD、聊天、导入导出、包签名、媒体预览。

风险：

- 路由文件过大。
- 包格式与图 API 耦合。

决策：SPLIT。

目标：

```text
core/services/node_pack_service.py
core/api_routes/node_pack_routes.py
```

### P1-4 策略分散

证据：

- `node_kinds` 策略。
- `plugin_registry` 节点类型。
- `feature_flags` / CDK。
- 启动器 `node_editor_cdk_enabled`。

决策：UNIFY 到 capability/policy 层。

### P1-5 市场与积分边界

现状：

- 市场挂单/订单/授权/手续费已通。
- 付费测试用临时用户验证过。
- 跨节点付费内容拉取未通。

决策：KEEP，DEFER 跨节点。

### P2-1 测试

现状：

- `scripts/node_stack_smoke.py` 覆盖图、市场、节点。
- 媒体、包、插件、端口校验多为手工测试。

决策：KEEP + 扩展。

### P2-2 交付

未完成：

- 客户端打包。
- 回归矩阵。
- 版本迁移。
- 跨节点包签名。

## 4. 决策表

| 对象 | 决策 | 目标 |
|---|---|---|
| node_assets | KEEP | 唯一主写 |
| node_catalog | UNIFY | 只读投影 |
| node_manifests | UNIFY | 只读投影 |
| scene_objects | KEEP | 图节点投影 |
| 智维空间渲染 | MERGE | 单一 SceneRenderer |
| 节点编辑器渲染 | KEEP | 独立编辑视图 |
| 聊天 | SPLIT+UNIFY | ChatView + Transport |
| 浮窗 | UNIFY | FloatingPanels |
| 插件 | UNIFY | 文件插件注册表 |
| 媒体 | KEEP | media_service + 统一路径 |
| 包 | SPLIT | node_pack_service |
| 市场 | KEEP | 不扩大范围 |
| 积分 | KEEP | 不重复账本 |
| 客户端 | DEFER | 后续打包 |

## 5. 执行顺序

### Phase 1：数据收口

1. 新建 NodeStore 读写 assets。
2. catalog/manifests 改为投影。
3. 删除启动时反向重建依赖。
4. 回归：创建/更新/删除/发布/市场。

验收：

```text
同一节点只写 node_assets
catalog/manifests 可从 assets 重建
无启动覆盖
```

### Phase 2：前端共享

1. 抽 ChatView。
2. 删除旧浮窗函数。
3. 抽 SceneRenderer。
4. 统一 LOD 与碰撞。

验收：

```text
节点编辑器聊天与正式聊天同构
所有浮窗走 FloatingPanels
智维空间只有一套渲染入口
```

### Phase 3：拆包与插件

1. node_pack_service。
2. 插件 manifest 动态节点。
3. 媒体路径统一。
4. 包版本迁移。

### Phase 4：测试与交付

1. 扩展 smoke。
2. 浏览器 E2E。
3. 本地打包预检。

## 6. 不做什么

- 不合并智维空间与节点编辑器 UI。
- 不为每个节点创建 HTML 浮窗。
- 不在数据迁移完成前删除旧表。
- 不在未回归前打包上传。

## 7. 当前已修复

- 推荐/附近 tab 任务节点消失：`__wisdomTasks` 未赋值。
- 重复插件注册表：改为包装旧 registry。
- 编辑器缩放：新增 −/＋/适应按钮。
- 顶部提示遮挡端口：`pointer-events:none`。
- 重复连线：后端拒绝。

## 8. 下一步

先做 Phase 1 的 NodeStore 收口，不继续加新功能。


## 9. Phase 1 进展（2026-12-13）

已完成：

- 用户节点创建、更新、删除改为只写 `node_assets`。
- 外部节点创建改为只写 `node_assets`。
- 启动重建在 assets 非空时跳过，避免覆盖主数据。
- 冒烟与用户节点生命周期验证通过。
- 删除后 `node_catalog` 与 `node_assets` 均无残留。

仍待：

- `node_workspace` 仍写 `node_manifests`，下一阶段改为投影。
- 官方节点增量补齐未做。
- 手动 rebuild 仍可从 catalog 覆盖，需要迁移为只补缺。


## 10. Phase 1 完成（增量 rebuild）

已完成：

- `rebuild_assets` 改为只补缺，不删除、不覆盖。
- `rebuild_all` 不再因 assets 非空跳过，而是增量补齐。
- 新官方节点重启后自动出现。
- 已有资产标题/配置不被覆盖。

验证：

- 插入临时官方节点 → rebuild 补齐 1 个。
- 已有 `si.task` 标题保持不变。
- 临时节点已清理。


## 11. Phase 2 前端清理

- 删除 node_editor 内旧的 chat 拖动/固定函数。
- 删除旧的 more 拖动/固定函数。
- 聊天、工具、小地图、媒体预览统一由 FloatingPanels 管理。
- 编辑器新增缩放按钮和适应按钮。
