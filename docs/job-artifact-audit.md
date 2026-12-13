# Job / Artifact 复用审计 v0.1

目的：判断现有异步任务与产物表能否复用，避免为新节点再造第二套。

## 1. 候选

```text
async_task_service
async_task_pool
agent_artifacts
attachments
asset_snapshots
uploads
```

## 2. async_task_service

现状：

```text
面向 harness tool manifest
提交后轮询 poll()
结果回传聊天 + trace
```

优点：

```text
已有提交/轮询/状态
```

问题：

```text
节点 Job 需要：
  graph_uid / node_id
  进度百分比
  取消
  外部设备状态
  重试
```

结论：

```text
不能直接当通用 NodeJob
可复用轮询思路，不复用表语义
```

## 3. async_task_pool

现状：

```text
工具异步任务池
与 async_task_service 绑定
```

结论：

```text
不直接复用
避免节点任务污染工具任务
```

## 4. agent_artifacts

现状：

```text
按 run_id 归属
用于 agent 运行产物
```

问题：

```text
节点产物需要：
  graph_uid
  node_id
  artifact_id
  format
  hash
  owner
  下游节点引用
```

结论：

```text
不直接复用
除非扩展 run_id 语义
```

## 5. attachments

现状：

```text
用户上传附件
按 file_id/url 使用
```

适合：

```text
用户输入
```

不适合：

```text
节点生成 STL/G-code
```

结论：

```text
用户上传走 attachments
生成产物走 artifact
不混用
```

## 6. 建议

不新建“每个领域一套”。

只新建一次：

```text
node_jobs
node_artifacts
```

由所有 3D/AR/工业/打印节点共用。

### node_jobs

```text
job_id
graph_uid
node_id
capability
status
progress
external_ref
error
created_at
finished_at
```

### node_artifacts

```text
artifact_id
graph_uid
node_id
kind
format
path
hash
bytes
created_at
```

规则：

```text
一个 Job 服务
一个 Artifact 服务
不按 3D/打印/工业拆表
```

## 7. 复用边界

```text
工具异步 → async_task_service
用户上传 → attachments
节点 Job → node_jobs
节点产物 → node_artifacts
agent 产物 → agent_artifacts
```

四类语义不同，不硬合并。

## 8. 验收

```text
[ ] 节点 Job 不复用工具任务表
[ ] 节点产物不复用上传附件表
[ ] 3D/打印/工业共用一套 Job/Artifact
[ ] 旧 tool/agent 流程不变
[ ] 任务解救逻辑不变
```

## 9. 下一步

```text
1. 定 node_jobs / node_artifacts 表
2. 迁移 geometry_service 产物登记
3. STL 预览从 artifact 读
4. 切片/打印只接 Job
```
