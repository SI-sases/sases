# 聊天复用决策 v0.1

## 结论

不做“整块 ChatView 强行复用”。

选择：

```text
共享协议
共享引用
共享附件
共享智能体列表
保留各自 transport / renderer
```

原因：

```text
正式聊天 = 会话流
节点编辑器 = 图内意图
两者语义不同
强行合并会把图状态塞进聊天
```

## 1. 当前重复

```text
正式聊天：
  /messages/stream
  chat_ui.js
  markdown
  tool cards

节点编辑器：
  /node-graphs/{uid}/intent
  内联 chatAdd
  节点引用
```

重复：

```text
消息结构
引用
附件
智能体选择
```

不重复：

```text
transport
图操作
节点结果
```

## 2. 复用契约

统一消息信封：

```json
{
  "role": "user",
  "content": "",
  "attachments": [],
  "references": [],
  "agent_id": ""
}
```

两边都遵守：

```text
references 结构一致
attachments 结构一致
agent_id 一致
role 一致
```

## 3. 保留差异

```text
正式聊天：
  流式
  markdown
  工具卡
  会话历史

节点编辑器：
  图意图
  ops
  节点引用
  运行结果
```

不强行统一：

```text
transport
renderer
graph ops
```

## 4. 后续可共享

```text
chat_protocol.js
  消息信封
  引用
  附件
  智能体

chat_view.js
  只共享纯消息渲染
```

暂不共享：

```text
stream transport
graph ops
```

## 5. 迁移步骤

```text
1. 定义 ChatEnvelope
2. 节点编辑器按信封发送
3. 正式聊天按信封发送
4. 引用/附件结构统一
5. 再抽共享渲染
```

## 6. 验收

```text
[ ] 两边 references 结构一致
[ ] 两边 attachments 结构一致
[ ] 两边 agent_id 一致
[ ] 节点编辑器不复制正式聊天 transport
[ ] 正式聊天不依赖图状态
[ ] 引用可跨视图识别
```

## 7. 不做什么

```text
不把 /messages/stream 塞进节点编辑器
不把 graph ops 塞进正式聊天
不复制第二套引用结构
不复制第二套附件结构
```

## 8. 待确认

```text
[ ] 接受“共享协议，不共享 transport”
[ ] 第一阶段只统一 references/attachments/agent
[ ] 渲染共享放到第二阶段
```
