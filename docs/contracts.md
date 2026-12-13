# SASES 框架契约 v0.1

状态：待确认
目标：先定契约，再写实现。

## 0. 六个契约

```text
CapabilitySpec
NodeSpec / PortSpec
Graph v2
JobSpec
ArtifactSpec
AdapterManifest
```

不再新增第七个总契约。

## 1. CapabilitySpec

```json
{
  "id": "xr.anchor",
  "domain": "xr",
  "kind": "node",
  "inputs": ["pose", "scene3d"],
  "outputs": ["anchor"],
  "runtime": "unbound",
  "adapter": null,
  "permissions": ["xr.session"],
  "risk": "medium",
  "confirm": false
}
```

规则：

```text
runtime: local | plugin | remote | unbound
unbound 不执行
缺适配器返回 blocked
不假装成功
```

## 2. NodeSpec / PortSpec

```json
{
  "type": "si.3d.box",
  "kind": "primitive",
  "inputs": [],
  "outputs": [
    {"name": "geometry", "type": "geometry"}
  ],
  "config_schema": {}
}
```

kind：

```text
primitive
reducer
adapter
compound
```

规则：

```text
输出可扇出
输入默认单连
multi 输入显式声明
compound 只能暴露声明端口
```

## 3. Graph v2

```json
{
  "schema_version": 2,
  "nodes": [],
  "edges": [
    {
      "from": "n1",
      "from_slot": "geometry",
      "to": "n2",
      "to_slot": "geometry"
    }
  ]
}
```

迁移：

```text
v1 边 from_port=out → 第一个输出槽
v1 边 to_port=in   → 第一个输入槽
旧图只读可开
保存写 v2
```

限制：

```text
最多 100 节点
最多 200 连线
组合嵌套最多 3 层
禁止环
```

## 4. JobSpec

```json
{
  "job_id": "job_x",
  "capability": "print.start",
  "status": "queued",
  "progress": 0,
  "external_ref": "",
  "artifact_refs": []
}
```

状态：

```text
queued
running
waiting_external
succeeded
failed
cancelled
```

规则：

```text
幂等
可取消
超时
失败可重试
外部状态可查询
```

## 5. ArtifactSpec

```json
{
  "artifact_id": "art_x",
  "kind": "geometry",
  "format": "stl",
  "uri": "artifact://...",
  "hash": "sha256",
  "owner": "user",
  "created_at": ""
}
```

规则：

```text
不存裸路径
必须有 hash
必须有 owner
可预览
可下载
可清理
```

## 6. AdapterManifest

```json
{
  "id": "sases.openscad",
  "capabilities": ["3d.openscad"],
  "runtime": "subprocess",
  "entrypoint": "adapter.py",
  "permissions": ["fs:workdir"],
  "timeout": 120
}
```

规则：

```text
只允许声明能力
不接受任意 shell
工作目录隔离
超时
权限白名单
```

## 7. 执行语义

```text
dry-run  只规划、校验、检查适配器
bound    已绑定适配器
unbound  缺适配器，blocked
running  执行中
waiting_external 外部任务
succeeded / failed / cancelled
```

禁止：

```text
unbound 当成功
dry-run 产生副作用
工业写入无确认
打印自动开始
```

## 8. 数据所有权

```text
node_assets     节点主数据
node_graphs     图
agent_artifacts 产物
credits         账本
node_trust      信任
plugin_registry 插件
```

禁止：

```text
同一实体两个主写
只存本地路径不登记
图里存大文件
聊天里存图结构
```

## 9. 兼容

```text
旧图 v1 可读
新图 v2 可写
旧节点资产不覆盖
旧 API 不删除，先标记 deprecated
```

## 10. 验收

```text
[ ] 一个能力注册表
[ ] 一个聊天实现
[ ] 一个 Job 服务
[ ] 一个产物入口
[ ] 一个插件注册表
[ ] 图 v1/v2 可读
[ ] unbound blocked
[ ] 组合可展开/打包
[ ] 适配器沙箱
[ ] 任务解救逻辑不变
```

## 11. 不做什么

```text
不实现 AR/VR 组件
不实现 Blender/FreeCAD 内核
不实现工业写入
不做完整打印
不新建第二套聊天/能力/产物/Job
```

## 12. 下一步

```text
1. 确认六个契约
2. 写迁移脚本
3. 写契约测试
4. 合并重复实现
5. 只做一个垂直切片
```
