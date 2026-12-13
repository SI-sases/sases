# SASES 客户端测试包 0.2.1-test

日期：2026-12-13
状态：测试包，未上传、未正式发布

## 包

```text
D:\SASES-Tasks\SASES_portable_release2.zip
718,563,978 bytes (685.3 MB)
sha256 63e4cd0e68666f62fba102087820395c521d3417ff61f759c01a3276833cb2a5
```

配套：

```text
SASES_portable_release2.zip.sha256
```

## 已验证

```text
[✓] onedir noconsole 启动器
[✓] 干净环境启动
[✓] 启动后自动建库
[✓] health 200
[✓] messages / node_artifacts / node_jobs
[✓] 注册 / 登录
[✓] 聊天发送
[✓] 节点图创建
[✓] si.3d.box
[✓] si.3d.transform
[✓] si.3d.export
[✓] STL artifact
[✓] artifact 查询
```

## 启动时间

```text
首次启动约 40-60 秒
```

测试时不要提前判定失败。

## 已知限制

```text
[ ] 未上传
[ ] 未正式发布
[ ] 未做真实干净机人工复验
[ ] noconsole 启动器依赖桌面环境
[ ] AR/VR/工业仅契约，无适配器
[ ] 长任务 Job 只完成基础状态接口
[ ] 3D 仅 box/transform/export
[ ] 未开放 CDK
```

## 复验步骤

```text
1. 解压 zip
2. 双击 SASES启动器.exe
3. 等 40-60 秒
4. 打开 http://127.0.0.1:8001
5. 注册
6. 发送消息
7. 建图：box → transform → export
8. 运行
9. 查看 artifact
```

## 回滚

```text
包是独立目录
删除目录即可回滚
不使用旧版 users.db
```

## 不包含

```text
没有用户数据库
没有 .env
没有个人密钥
没有真实工业适配器
```
