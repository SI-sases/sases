# SASES 新版本打包与热更新 SOP

## 一、原则

```text
本地未验证通过，不打包。
非必要不打包。
先热更新小步验证，再考虑完整安装包。
旧版本内容必须逐项对照，防止遗漏。
```

---

## 二、打包前门禁

```text
[ ] 465+ tests passed
[ ] Hive Eval passed
[ ] 三节点 health 200
[ ] 聊天窗口真实 UI 验证
[ ] 附件上传/读取
[ ] Stop / 刷新恢复
[ ] 队列删除/编辑/steer
[ ] 审批允许/拒绝/超时
[ ] 版本号与 BUILD_INFO 正确
```

任一项失败：

```text
停止打包，先修复或回滚
```

---

## 三、旧版本对照清单

打包前必须对照上一版 `sases-portable-ux.zip`：

```text
static/index.html
static/modules/
static/dist/app.v2.min.js
static/assets/
static/icons/
core/
harness_modules/
scripts/
launcher/SASES启动器.exe
python-embed/
docs/client-ux/
client_config.example.json
client_version.json
BUILD_INFO.json
```

检查：

```text
[ ] static/dist 是否被误排除
[ ] docs/client-ux 是否随包
[ ] launcher exe 是否为新版
[ ] python-embed 是否可用
[ ] 没有 .env / users.db / 私钥
[ ] app.v2 的 ?v= 已更新
```

---

## 四、本地热更新 SOP

```text
1. 备份
   data/users.db
   static/
   core/
   launcher/
   .env（如存在）

2. 只替换变更文件
   不整目录覆盖

3. 重启本地服务
   等待 /health = 200

4. 冒烟
   打开聊天窗口
   发送一条普通消息
   刷新页面
   检查历史与 Agent 标识

5. 失败回滚
   恢复备份文件
   重启
   /health 验证
```

---

## 四·五、生成热更包

只打包变更文件：

```bash
python scripts/build_hotfix.py \
  --files static/modules/chat.js static/dist/app.v2.min.js \
  --version 1.0.5 --build 20261207-r1 \
  --out-dir D:\sases_build\hotfix
```

产物：

```text
client_update_1.0.5.zip
client_version.json
```

把两个文件放到服务器：

```text
/static/downloads/
```

客户端 `client_config.json` 的 `update_manifest_url` 指向：

```text
/static/downloads/client_version.json
```

## 五、完整打包 SOP

```text
1. 确认门禁全过
2. 生成 launcher exe
3. 运行 build_portable.py --check
4. 构建 zip
5. 检查 zip
   docs/client-ux 4+ md
   static/dist/app.v2.min.js
   无 users.db/.env
6. 解压到独立目录
7. 启动包内服务到 8011
8. /health 200
9. /static/dist/app.v2.min.js 200
10. 记录 sha256
```

命令：

```powershell
cd C:\Users\xiaomai\sases
.\venv312\Scripts\python.exe scripts\build_portable.py `
  --out D:\sases_build\sases-portable-ux.zip `
  --stage D:\sases_build\portable_stage_ux `
  --python-embed D:\sases_build\python-embed-src `
  --launcher-exe "C:\Users\xiaomai\sases\launcher\dist\SASES启动器.exe"
```

---

## 六、热更新回滚

```text
1. 停服务
2. 恢复备份
3. 清 runtime_port.json（如端口异常）
4. 启动
5. /health 200
6. 聊天窗口冒烟
```

保留：

```text
上一版 zip
上一版 sha256
users.db 备份
```

---

## 七、禁止

```text
[ ] 未验证就打包
[ ] 把 .env 打进包
[ ] 把 users.db 打进包
[ ] 用旧 static/dist 覆盖新代码
[ ] 跳过 docs/client-ux
[ ] 热更新整目录覆盖
```

---

## 八、当前建议

```text
先不发布新包。
先完成：
  主 AGI 反馈链路
  子 AGI 汇报
  本地完整冒烟
再按本 SOP 打包。
```
