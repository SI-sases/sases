# SASES 框架决策基线 v0.1

状态：待用户确认
日期：2026-12-13
目的：先确定总框架，再继续写功能代码。

## 0. 结论

SASES 不是“让用户搭节点的工具”。

SASES 是：

```text
用户表达意图
主 AGI 生成能力计划
子 AGI 执行
适配器造轮子
聊天呈现结果
节点画布按需查看和微调
```

节点编辑器保留执行能力，但默认不是用户主界面。

## 1. 七个决策

### D1 用户入口

选择：聊天优先。

```text
默认：一句话输入
可选：打开画布
```

用户不需要先学节点、端口、连线。

### D2 聊天与图的主从

选择：聊天是意图，图是计划。

```text
聊天不复制图
图不复制聊天
图是聊天的执行底稿
```

图可以在聊天里被引用、解释、修改。

### D3 能力协议

选择：能力契约优先，实现可缺省。

```json
{
  "id": "xr.anchor",
  "domain": "xr",
  "inputs": ["pose", "scene3d"],
  "outputs": ["anchor"],
  "permissions": ["xr.session"],
  "runtime": "unbound",
  "risk": "medium",
  "confirm": false
}
```

规则：

```text
unbound 不执行
缺适配器明确提示
不假装成功
```

### D4 主 AGI / 子 AGI / 执行器

选择：三层职责分离。

```text
主 AGI：理解、拆解、分配、验收
子 AGI：执行一个子图
执行器：调用工具和适配器
```

约束：

```text
一个产物一个写者
子 AGI 不改别人的节点
冲突由主 AGI 合并
```

### D5 工业软件边界

选择：连接器，不重做工业软件。

```text
只读优先
写入必须确认
必须审计
必须限制参数
必须可回滚
```

不重做：

```text
CAD
PLM
ERP
MES
PLC 编程
机器人编程
```

只做：

```text
查询
读取
生成任务
提交任务
查询状态
取消
```

### D6 审批与安全

选择：按风险分级。

```text
读：自动
写：确认
设备：二次确认
危险：禁止自动
```

不可信组合节点：

```text
不能直接打印
不能直接写工业设备
不能绕过确认
```

### D7 第一垂直切片

选择：3D 打印只读/预览优先。

```text
第一阶段：
  3D 几何
  STL
  预览
  切片 dry-run

第二阶段：
  打印确认
  上传
  开始
```

不先做完整工业软件。

## 2. 架构

```text
SASES Chat
  ↓
主 AGI Planner
  ↓
Capability Plan Graph
  ↓
Dispatcher
  ├─ 子 AGI A
  ├─ 子 AGI B
  └─ 子 AGI C
  ↓
Executors / Adapters
  ↓
Artifacts / Evidence / Job Status
  ↓
Chat Cards
  ↕
Node Editor（查看/微调）
```

## 3. 用户流程

### 默认

```text
用户：帮我做一个桌面小盒子，导出 STL
主 AGI：方案卡（3 步）
用户：执行
系统：进度卡
系统：结果卡（预览/下载/打开画布）
```

### 高级

```text
用户：打开画布
系统：显示已生成的图
用户：选中节点 → 引用到聊天
用户：改参数 / 拆组合
```

## 4. 节点模型

只保留四类：

```text
primitive   原子能力
reducer     多输入归约
adapter     外部实现
compound    子图组合
```

不新增第五类。

### 组合与拆解

```text
任意组合节点可展开
任意选中子图可打包
组合只暴露声明的输入/输出
组合嵌套最多 3 层
```

### 槽位

```text
边绑定 from_slot / to_slot
输出可扇出
输入默认单连
multi 输入显式声明
```

## 5. 聊天与画布融合

共用：

```text
ChatView
ChatTransport
引用
附件
智能体选择
消息持久化
```

聊天内卡片：

```text
方案卡
执行卡
节点引用卡
产物卡
```

画布内：

```text
同一张图
同一批结果
可回到聊天
```

禁止：

```text
画布另做一套输入框
画布另做一套聊天
聊天另做一套图
```

## 6. 能力域

首批：

```text
3d
xr
industrial
print
media
```

XR 只做契约：

```text
xr.session
xr.anchor
xr.track
xr.overlay
xr.render
xr.input
xr.audio
xr.capture
```

不造真实 AR/VR 组件。

工业只做契约：

```text
industrial.cad.read
industrial.erp.query
industrial.mes.status
industrial.plc.read
industrial.robot.job
industrial.printer.print
```

## 7. 执行语义

```text
dry-run：只规划、校验、检查适配器
bound：已绑定适配器
unbound：缺适配器，blocked
running：执行中
waiting_external：等待设备/外部任务
succeeded / failed / cancelled
```

禁止：

```text
unbound 当成功
dry-run 产生真实副作用
工业写入无确认
```

## 8. 第一阶段实现顺序

```text
1. 能力契约
2. 计划图
3. 槽位
4. 组合/拆解
5. 聊天卡片
6. 3D 预览
7. 切片 dry-run
8. 打印确认
```

## 9. 验收

```text
[ ] 用户一句话得到方案
[ ] 用户不需要先建节点
[ ] 执行前有确认
[ ] 执行中一个进度卡
[ ] 完成后能打开画布
[ ] 画布能回到聊天
[ ] 引用能跨聊天/画布
[ ] unbound 明确 blocked
[ ] 组合节点可展开/打包
[ ] 工业写入必须确认
[ ] 任务解救逻辑不变
```

## 10. 不做

```text
不重做 CAD/ERP/MES
不把 Blender 塞进节点
不暴露任意 shell
不自动执行工业写入
不让用户先学节点
不在框架确定前堆功能
```

## 11. 待确认

```text
[ ] D1 聊天优先
[ ] D2 聊天/图主从
[ ] D3 能力契约
[ ] D4 三层职责
[ ] D5 工业连接器边界
[ ] D6 风险分级
[ ] D7 3D 打印垂直切片
```

确认后进入 Phase 1，不再改总框架。
