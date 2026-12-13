# SASES 客户端 0.2.17-test（B 端验证）

日期：2026-12-13
状态：已上传 GitHub prerelease

## 下载

https://github.com/SI-sases/sases/releases/tag/v0.2.17-client-test

## 包

```text
SASES_portable_release18.zip
686.3 MB
27046 files
sha256 bded6c1dce6b4408c44a52e365b6ff5b640083d30404263536a0b9c24aff0666
```

## 本版重点

```text
节点编辑器空白拖动平移
多轨钢琴卷帘
MIDI 导入表单
图片图层显示/复制/预览/撤销
视频拼接保留音轨
媒体文件选择
```

## 启动

```text
1. 解压
2. 双击 SASES启动器.exe
3. 等 40-60 秒
4. 浏览器打开 127.0.0.1:8001
```

## 已验证

```text
[✓] noconsole 启动器
[✓] 干净环境启动
[✓] health 200
[✓] 147 张表
[✓] 节点编辑器
[✓] 分类悬浮面板
[✓] 多轨钢琴卷帘
```

## B 端验证重点

```text
[ ] 空白拖动平移
[ ] 节点拖动
[ ] M 框选
[ ] 多轨钢琴卷帘
[ ] 图片图层
[ ] 视频裁剪
[ ] 媒体文件选择
[ ] 注册/登录
```

## 已知限制

```text
[!] 测试 release，不是正式稳定版
[!] 录音在当前机器未通过
[!] ASIO 未实现
[!] VST 宿主未实现
```

## 回滚

```text
独立目录
删除目录即可
```
